"""Admin document management: list, upload, refresh, delete, inspect.

Ingesting takes from seconds (one PDF) to minutes (every seed source), so
upload and refresh only start a background job and return at once; the
dashboard polls GET /api/documents to watch the status change.
"""

import uuid
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.dependencies import get_db, require_admin
from app.models import Document, DocumentChunk, DocumentFile, DocumentType, IngestionLog
from app.schemas import ChunkOut, DocumentOut, IngestionLogOut, IngestionStarted, RefreshRequest
from app.services import faq_processor, ingestion

router = APIRouter(prefix="/api/documents", tags=["documents"])

DOCUMENT_NOT_FOUND = "This document could not be found."
JOB_RUNNING = "Documents are already being indexed. Please wait until that finishes."
NOT_A_PDF = "Please choose a PDF file."
NOT_A_CSV = "Please choose a CSV file (in SharePoint: Export > Export to CSV)."
NEED_TITLE = "Please give the FAQ a title, e.g. \"AUPP Student Portal FAQ\"."
# FAQ lists are small (a few hundred rows of text).
MAX_FAQ_UPLOAD_MB = 2
LOGS_LISTED = 50


@router.get("", response_model=list[DocumentOut], dependencies=[Depends(require_admin)])
def list_documents(db: Session = Depends(get_db)) -> list[DocumentOut]:
    chunk_counts = dict(
        db.execute(select(DocumentChunk.document_id, func.count()).group_by(DocumentChunk.document_id)).all()
    )
    latest_messages = _latest_log_messages(db)
    # Ids only: loading document.file would read every uploaded PDF's bytes.
    uploaded = set(db.scalars(select(DocumentFile.document_id)))
    documents = db.scalars(select(Document).order_by(Document.document_type, Document.title)).all()
    return [
        DocumentOut(
            id=document.id,
            title=document.title,
            source_url=document.source_url,
            document_type=document.document_type,
            status=document.status,
            version=document.version,
            last_indexed_at=document.last_indexed_at,
            created_at=document.created_at,
            chunk_count=chunk_counts.get(document.id, 0),
            is_upload=document.id in uploaded,
            last_message=latest_messages.get(document.id),
        )
        for document in documents
    ]


@router.post(
    "/upload",
    response_model=IngestionStarted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_admin)],
)
def upload_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(default=None, max_length=255),
    db: Session = Depends(get_db),
) -> IngestionStarted:
    """Upload a PDF (max MAX_UPLOAD_MB) and index it in the background.
    Uploading a file with the same name again replaces the earlier upload
    (keeping its title unless a new one is given)."""
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    filename = (file.filename or "document.pdf").strip()
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, NOT_A_PDF)
    # Read one byte more than allowed, to detect a file that is too big without reading all of it.
    pdf_bytes = file.file.read(max_bytes + 1)
    if len(pdf_bytes) > max_bytes:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"The file is too big. The limit is {get_settings().max_upload_mb} MB.",
        )
    if not pdf_bytes.startswith(b"%PDF"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, NOT_A_PDF)

    if not ingestion.try_start_job():
        raise HTTPException(status.HTTP_409_CONFLICT, JOB_RUNNING)
    try:
        document = ingestion.save_upload(db, filename, (title or "").strip() or None, pdf_bytes)
    except Exception:
        ingestion.release_job()
        raise
    background_tasks.add_task(ingestion.run_job, [document.id])
    return IngestionStarted(message=f"Uploaded {filename}. Indexing has started.", document_ids=[document.id])


@router.post(
    "/upload-faq",
    response_model=IngestionStarted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_admin)],
)
def upload_faq(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(max_length=255),
    source_url: str = Form(max_length=1000),
    db: Session = Depends(get_db),
) -> IngestionStarted:
    """Upload an FAQ list exported from the AUPP Student Portal as CSV (max
    MAX_FAQ_UPLOAD_MB) and index it in the background. Uploading with the same
    title again replaces that FAQ document. `source_url` is the portal list that
    answers cite (faq_processor.PORTAL_LISTS, or another portal address)."""
    title = title.strip()
    if not title:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, NEED_TITLE)
    try:
        source_url = faq_processor.check_portal_url(source_url)
    except faq_processor.FaqError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    if used_by := ingestion.faq_link_used_by(db, source_url, title):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f'This Student Portal link is already the source of "{used_by}". Each FAQ list needs its own link.',
        )
    filename = (file.filename or "faq.csv").strip()
    if not filename.lower().endswith(".csv"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, NOT_A_CSV)
    max_bytes = MAX_FAQ_UPLOAD_MB * 1024 * 1024
    csv_bytes = file.file.read(max_bytes + 1)
    if len(csv_bytes) > max_bytes:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"The file is too big. The limit is {MAX_FAQ_UPLOAD_MB} MB."
        )
    # Checked now, so a file that can't be used (e.g. a row naming a person)
    # is never stored; the admin edits the CSV and uploads it again.
    try:
        faq = faq_processor.read_faq(csv_bytes)
    except faq_processor.FaqError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))

    if not ingestion.try_start_job():
        raise HTTPException(status.HTTP_409_CONFLICT, JOB_RUNNING)
    try:
        document = ingestion.save_faq_upload(db, filename, title, csv_bytes, source_url)
    except Exception:
        ingestion.release_job()
        raise
    background_tasks.add_task(ingestion.run_job, [document.id])
    count = len(faq.entries)
    message = f'Uploaded "{title}": {count} question{"" if count == 1 else "s"}.'
    if faq.skipped:
        rows = "1 row" if faq.skipped == 1 else f"{faq.skipped} rows"
        message += f" {rows} skipped (empty question or answer)."
    if faq.approved_names:
        message += f" Approved names kept: {', '.join(faq.approved_names)}."
    return IngestionStarted(message=f"{message} Indexing has started.", document_ids=[document.id])


@router.post(
    "/refresh",
    response_model=IngestionStarted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_admin)],
)
def refresh_documents(
    background_tasks: BackgroundTasks, body: RefreshRequest, db: Session = Depends(get_db)
) -> IngestionStarted:
    """Re-index the given documents, or every seed source if none are given.
    Unchanged documents are skipped without calling the embedding API."""
    if not ingestion.try_start_job():
        raise HTTPException(status.HTTP_409_CONFLICT, JOB_RUNNING)
    try:
        if body.document_ids:
            found = set(db.scalars(select(Document.id).where(Document.id.in_(body.document_ids))))
            document_ids = [document_id for document_id in body.document_ids if document_id in found]
            if not document_ids:
                raise HTTPException(status.HTTP_404_NOT_FOUND, DOCUMENT_NOT_FOUND)
        else:
            document_ids = [document.id for document in ingestion.sync_seed_documents(db)]
        ingestion.mark_pending(db, document_ids)
    except Exception:
        ingestion.release_job()
        raise
    background_tasks.add_task(ingestion.run_job, document_ids)
    count = len(document_ids)
    return IngestionStarted(
        message=f"Refreshing {count} document{'s' if count != 1 else ''}.", document_ids=document_ids
    )


@router.get("/logs", response_model=list[IngestionLogOut], dependencies=[Depends(require_admin)])
def ingestion_logs(db: Session = Depends(get_db)) -> list[IngestionLogOut]:
    """The most recent ingestion runs, newest first."""
    rows = db.execute(
        select(IngestionLog, Document.title)
        .join(Document)
        .order_by(IngestionLog.started_at.desc())
        .limit(LOGS_LISTED)
    ).all()
    return [
        IngestionLogOut(
            id=log.id,
            document_id=log.document_id,
            document_title=title,
            status=log.status,
            message=log.message,
            chunks_created=log.chunks_created,
            started_at=log.started_at,
            finished_at=log.finished_at,
        )
        for log, title in rows
    ]


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin)])
def delete_document(document_id: uuid.UUID, db: Session = Depends(get_db)) -> Response:
    """Delete a document, its chunks (Chroma and Postgres), its file and its logs.
    A deleted seed source comes back the next time every seed source is refreshed."""
    if ingestion.job_is_running():
        raise HTTPException(status.HTTP_409_CONFLICT, JOB_RUNNING)
    document = _get_document(db, document_id)
    ingestion.delete_document(db, document)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{document_id}/chunks", response_model=list[ChunkOut], dependencies=[Depends(require_admin)])
def document_chunks(document_id: uuid.UUID, db: Session = Depends(get_db)) -> list[DocumentChunk]:
    _get_document(db, document_id)
    return list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
    )


@router.get("/{document_id}/file", response_class=Response)
def uploaded_file(document_id: uuid.UUID, db: Session = Depends(get_db)) -> Response:
    """The PDF of an uploaded document. Public, like the AUPP website, because
    source cards under answers link here. An FAQ's stored CSV is not served:
    its answers cite the Student Portal list instead, and the raw export holds
    portal-only paths."""
    document = db.get(Document, document_id)
    if document is None or document.file is None or document.document_type != DocumentType.pdf:
        raise HTTPException(status.HTTP_404_NOT_FOUND, DOCUMENT_NOT_FOUND)
    return Response(
        content=document.file.data,
        media_type=document.file.content_type,
        # inline: open in the browser's PDF viewer (which understands #page=N).
        headers={"Content-Disposition": content_disposition(document.file.filename)},
    )


def content_disposition(filename: str) -> str:
    """The Content-Disposition header for an uploaded PDF.

    HTTP headers may only hold Latin-1 text, so a name such as
    "Handbook – 2026.pdf" (en dash) or a Khmer name made the response fail
    with an error. Browsers read the real name from `filename*` (UTF-8,
    percent-encoded, RFC 6266); `filename` is a plain-ASCII copy for old ones.
    """
    ascii_name = "".join(c if " " <= c <= "~" and c not in '"\\' else "_" for c in filename)
    return f"inline; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"


def _get_document(db: Session, document_id: uuid.UUID) -> Document:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, DOCUMENT_NOT_FOUND)
    return document


def _latest_log_messages(db: Session) -> dict[uuid.UUID, str | None]:
    """Each document's most recent ingestion log message."""
    newest = (
        select(IngestionLog.document_id, func.max(IngestionLog.started_at).label("started_at"))
        .group_by(IngestionLog.document_id)
        .subquery()
    )
    rows = db.execute(
        select(IngestionLog.document_id, IngestionLog.message).join(
            newest,
            (IngestionLog.document_id == newest.c.document_id)
            & (IngestionLog.started_at == newest.c.started_at),
        )
    ).all()
    return dict(rows)
