"""Ingestion pipeline: fetch -> clean -> chunk -> embed -> store.

Every run of `ingest_document` writes one row to `ingestion_logs`, whether it
succeeds or fails, so the admin can see what happened and retry.

Each chunk's vector is also saved in Postgres. Render's free server loses the
Chroma files whenever it restarts or wakes from sleep; `start_restore_if_empty`
then refills Chroma from Postgres without calling the embedding API, whose free
tier (1000 per day) could not re-embed the whole index on every wake-up.
"""

import logging
import threading
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    Document,
    DocumentChunk,
    DocumentFile,
    DocumentStatus,
    DocumentType,
    IngestionLog,
    IngestionStatus,
)
from app.seed_sources import SEED_SOURCES, find_seed_source
from app.services import answer_cache, cleaner, faq_processor, pdf_processor, scraper, vector_store
from app.services.chunker import Chunk, Section, chunk_sections
from app.services.embedder import MissingApiKeyError, MissingLocalPackagesError, embed_in_batches
from app.services.retry import DailyQuotaError, RateLimitError

logger = logging.getLogger(__name__)

# Errors whose message is already written for the admin.
READABLE_ERRORS = (
    scraper.FetchError,
    pdf_processor.PdfError,
    faq_processor.FaqError,
    MissingApiKeyError,
    MissingLocalPackagesError,
    vector_store.EmbeddingModelMismatchError,
)


DAILY_QUOTA_MESSAGE = (
    "The embedding provider's free-tier daily quota is used up (Gemini: 1000 embeddings "
    "per day, reset at midnight Pacific time). Run the ingestion again after the reset."
)


class IngestionError(Exception):
    pass


# Only one ingestion job runs at a time (refresh or upload from the admin
# dashboard), so two jobs never write the same document's chunks at once.
_job_lock = threading.Lock()


def try_start_job() -> bool:
    """Reserve the ingestion job slot. False if a job is already running.
    The caller must then run run_job, which frees the slot when it ends."""
    return _job_lock.acquire(blocking=False)


def release_job() -> None:
    """Free the job slot without running a job (e.g. the request failed after reserving it)."""
    _job_lock.release()


def job_is_running() -> bool:
    return _job_lock.locked()


# Set while the index is being copied back from the database after a restart
# (on Render this takes about 90 s). Chat waits until it is clear, because an
# answer searched in a half-filled index could be wrong and then be cached.
# An ordinary job (an admin's upload or refresh) does not set it: the rest of
# the index is complete then, so chat keeps working.
_restoring = threading.Event()


def is_restoring() -> bool:
    return _restoring.is_set()


def run_job(document_ids: list[uuid.UUID]) -> None:
    """Ingest the documents one by one (runs in the background after the
    admin's request has returned). Stops early if the daily quota runs out."""
    try:
        with SessionLocal() as db:
            for document_id in document_ids:
                document = db.get(Document, document_id)
                if document is None:  # deleted while waiting
                    continue
                log = ingest_document(db, document)
                if log.message == DAILY_QUOTA_MESSAGE:
                    break
    except Exception:
        logger.exception("Ingestion job failed")
    finally:
        release_job()


def start_restore_if_empty() -> bool:
    """On startup: if Chroma is empty (e.g. Render wiped it), refill it in the
    background so the API can answer /api/health at once. Returns True if started."""
    if vector_store.get_collection().count() > 0 or not try_start_job():
        return False
    _restoring.set()  # before the thread starts, so no question slips in first
    threading.Thread(target=_restore_then_ingest, name="index-restore", daemon=True).start()
    return True


def _restore_then_ingest() -> None:
    """Copy saved vectors back into Chroma, then ingest the documents that had none.

    Chat is allowed again as soon as the saved vectors are back: documents that
    still need embedding (e.g. a new upload) can take minutes and are only a
    small part of the index.
    """
    try:
        with SessionLocal() as db:
            missing = restore_index(db)
        logger.info("Vector index restored from the database; %d documents still to ingest", len(missing))
    except Exception:
        logger.exception("Restoring the vector index failed")
        release_job()
        return
    finally:
        _restoring.clear()
    run_job(missing)  # frees the job slot when it ends


def restore_index(db: Session) -> list[uuid.UUID]:
    """Add every saved vector of the current embedding model to Chroma.

    Returns the ids of documents that could not be restored (never indexed,
    failed, or embedded with another model), so they can be ingested instead.
    """
    sync_seed_documents(db)
    document_ids = db.scalars(select(Document.id).order_by(Document.created_at)).all()
    missing = []
    for document_id in document_ids:
        document = db.get(Document, document_id)
        chunks = _stored_chunks(db, document_id)
        if document.status == DocumentStatus.indexed and _has_vectors(chunks):
            _restore_document(document, chunks)
        else:
            missing.append(document_id)
        db.expunge_all()  # one document's vectors in memory at a time (Render has 512 MB)
    return missing


def mark_pending(db: Session, document_ids: list[uuid.UUID]) -> None:
    """Show the documents as pending on the dashboard until the job reaches them."""
    for document_id in document_ids:
        if document := db.get(Document, document_id):
            document.status = DocumentStatus.pending
    db.commit()


def save_upload(db: Session, filename: str, title: str | None, pdf_bytes: bytes) -> Document:
    """Store an uploaded PDF in Postgres (it must survive free-tier restarts).

    Uploading a file with the same name as an earlier upload replaces that
    document's file; ingesting it then replaces its chunks and raises its version.
    Without a title, a new upload is named after its file, and a re-upload keeps its title.
    """
    document = db.scalar(
        select(Document).join(DocumentFile).where(DocumentFile.filename == filename)
    )
    if document is None:
        document_id = uuid.uuid4()
        document = Document(
            id=document_id,
            title=title or filename.rsplit(".", 1)[0],
            # Source cards link here; the API serves the stored file at this path.
            source_url=f"/api/documents/{document_id}/file",
            document_type=DocumentType.pdf,
            status=DocumentStatus.pending,
        )
        document.file = DocumentFile(
            filename=filename, content_type="application/pdf", data=pdf_bytes, size_bytes=len(pdf_bytes)
        )
        db.add(document)
    else:
        document.title = title or document.title
        document.status = DocumentStatus.pending
        document.file.data = pdf_bytes
        document.file.size_bytes = len(pdf_bytes)
    db.commit()
    return document


def faq_link_used_by(db: Session, source_url: str, title: str) -> str | None:
    """The title of another document that already cites this link, if any.
    Each FAQ list needs its own link (documents.source_url is unique)."""
    other = db.scalar(select(Document).where(Document.source_url == source_url))
    if other is None or (other.document_type == DocumentType.faq and other.title.lower() == title.lower()):
        return None
    return other.title


def save_faq_upload(db: Session, filename: str, title: str, csv_bytes: bytes, source_url: str) -> Document:
    """Store an uploaded FAQ list (CSV exported from the AUPP Student Portal) in
    Postgres, like an uploaded PDF, so the startup restore can re-index it.

    FAQs are matched by title, not file name: SharePoint names every export
    after its list ("FAQs.csv"), so the title is what tells the two lists apart.
    Uploading with the same title (any letter case) replaces that document's file.

    `source_url` is the Student Portal list that answers cite. If it or the
    title changes, the document's entries are taken out of Chroma: the job then
    puts them back with the new link and title (from the vectors saved in
    Postgres, so nothing is re-embedded if the questions are unchanged).
    """
    document = db.scalar(
        select(Document).where(
            Document.document_type == DocumentType.faq,
            func.lower(Document.title) == title.lower(),
        )
    )
    if document is None:
        document_id = uuid.uuid4()
        document = Document(
            id=document_id,
            title=title,
            source_url=source_url,
            document_type=DocumentType.faq,
            status=DocumentStatus.pending,
        )
        document.file = DocumentFile(
            filename=filename, content_type="text/csv", data=csv_bytes, size_bytes=len(csv_bytes)
        )
        db.add(document)
    else:
        if document.title != title or document.source_url != source_url:
            vector_store.delete_document_chunks(document.id)
            answer_cache.clear()  # cached answers show the old link
        document.title = title
        document.source_url = source_url
        document.status = DocumentStatus.pending
        document.file.filename = filename
        document.file.data = csv_bytes
        document.file.size_bytes = len(csv_bytes)
    db.commit()
    return document


def delete_document(db: Session, document: Document) -> None:
    """Remove a document's vectors from Chroma, then the document itself
    (its chunks, file and logs go with it)."""
    vector_store.delete_document_chunks(document.id)
    db.delete(document)
    db.commit()
    answer_cache.clear()  # cached answers may cite the deleted document


def sync_seed_documents(db: Session) -> list[Document]:
    """Make sure every seed source has a row in `documents`. Returns them in seed order."""
    documents = []
    for source in SEED_SOURCES:
        document = db.scalar(select(Document).where(Document.source_url == source.url))
        if document is None:
            document = Document(
                title=source.title,
                source_url=source.url,
                document_type=source.document_type,
                status=DocumentStatus.pending,
            )
            db.add(document)
        else:
            document.title = source.title
        documents.append(document)
    db.commit()
    return documents


def ingest_document(db: Session, document: Document) -> IngestionLog:
    """Index one document, replacing any chunks from its previous version.

    If the document's text has not changed since it was last indexed, nothing
    is re-embedded: the free tier allows only 1000 embeddings per day.
    """
    log = IngestionLog(document_id=document.id, status=IngestionStatus.running)
    db.add(log)
    db.commit()

    try:
        vector_store.ensure_embedding_model_matches()
        chunks = load_chunks(document)
        if not chunks:
            raise IngestionError("No text was found in this document")
        if _is_unchanged(db, document, chunks):
            document.status = DocumentStatus.indexed
            log.status = IngestionStatus.success
            log.message = f"Unchanged since version {document.version}; nothing re-embedded"
        else:
            # Embed before deleting anything: if embedding fails, the previous
            # version of the document stays searchable.
            # End the transaction first: a big PDF takes minutes to embed, and Neon
            # closes a connection left idle in a transaction for 5 minutes.
            db.commit()
            embeddings = embed_in_batches([chunk.text for chunk in chunks])
            _replace_chunks(db, document, chunks, embeddings)
            answer_cache.clear()  # cached answers may quote the old text
            log.status = IngestionStatus.success
            log.chunks_created = len(chunks)
            log.message = f"Indexed {len(chunks)} chunks (version {document.version})"
    except Exception as exc:
        db.rollback()
        logger.warning("Ingestion failed for %s: %s", document.source_url, exc)
        document.status = DocumentStatus.failed
        log.status = IngestionStatus.failed
        log.message = _describe_error(exc)

    log.finished_at = datetime.now(timezone.utc)
    db.commit()
    return log


def start_rebuild(db: Session) -> list[Document]:
    """Empty the vector index and return every document (seed sources and uploads),
    which the caller then passes to ingest_document one by one.

    Needed after changing the embedding model, because vectors from different
    models cannot be compared.
    """
    sync_seed_documents(db)
    vector_store.reset_collection()
    answer_cache.clear()
    return list(db.scalars(select(Document).order_by(Document.created_at)).all())


def load_chunks(document: Document) -> list[Chunk]:
    """The document's chunks. An FAQ list gives one chunk per question
    (never split); web pages and PDFs are split into sections, then chunks."""
    if document.document_type == DocumentType.faq:
        return faq_processor.faq_chunks(faq_processor.read_faq(document.file.data).entries, document.title)
    return chunk_sections(load_sections(document))


def load_sections(document: Document) -> list[Section]:
    if document.document_type == DocumentType.webpage:
        sections = scraper.fetch_webpage_sections(document.source_url)
    else:
        # Uploaded PDFs are stored in Postgres; seed PDFs are downloaded from AUPP.
        pdf_bytes = document.file.data if document.file else _download_pdf(document.source_url)
        sections = pdf_processor.extract_pdf_sections(pdf_bytes, document.title)
    source = find_seed_source(document.source_url)
    if source and source.skip_paragraphs:
        sections = skip_paragraphs(sections, source.skip_paragraphs)
    return sections


def skip_paragraphs(sections: list[Section], starts: tuple[str, ...]) -> list[Section]:
    """Leave out the out-of-date paragraphs a seed source lists, and any section left empty."""
    kept = []
    for section in sections:
        lines = cleaner.drop_skipped_paragraphs(section.text.split("\n"), starts)
        if lines:
            kept.append(Section(title=section.title, text="\n".join(lines), page_number=section.page_number))
    return kept


def _download_pdf(url: str) -> bytes:
    response = scraper.fetch_url(url)
    if not response.content.startswith(b"%PDF"):
        raise scraper.FetchError(f"{url} did not return a PDF file")
    return response.content


def _is_unchanged(db: Session, document: Document, chunks: list[Chunk]) -> bool:
    """True if the new chunks equal the stored ones and their vectors for the
    current embedding model are saved, so nothing needs embedding.

    If Chroma lost the vectors (after `--reindex` or a restart that wiped it),
    they are copied back from Postgres.
    """
    stored = _stored_chunks(db, document.id)
    stored_chunks = [(c.content, c.section_title, c.page_number) for c in stored]
    new_chunks = [(c.text, c.section_title, c.page_number) for c in chunks]
    if not stored or stored_chunks != new_chunks or not _has_vectors(stored):
        return False
    if set(vector_store.document_chunk_ids(document.id)) != {c.chroma_id for c in stored}:
        _restore_document(document, stored)
    return True


def _stored_chunks(db: Session, document_id: uuid.UUID) -> list[DocumentChunk]:
    return list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        ).all()
    )


def _has_vectors(chunks: list[DocumentChunk]) -> bool:
    """True if every chunk has a saved vector from the embedding model in use."""
    model = get_settings().embedding_model_id
    return bool(chunks) and all(c.embedding is not None and c.embedding_model == model for c in chunks)


def _restore_document(document: Document, chunks: list[DocumentChunk]) -> None:
    """Put a document's saved vectors back into Chroma (no embedding API call)."""
    ingested_at = document.last_indexed_at or datetime.now(timezone.utc)
    vector_store.delete_document_chunks(document.id)
    vector_store.add_chunks(
        ids=[c.chroma_id for c in chunks],
        texts=[c.content for c in chunks],
        embeddings=[list(c.embedding) for c in chunks],
        metadatas=[
            _chunk_metadata(
                document,
                Chunk(text=c.content, section_title=c.section_title, page_number=c.page_number, chunk_index=c.chunk_index),
                ingested_at,
            )
            for c in chunks
        ],
    )


def _replace_chunks(
    db: Session, document: Document, chunks: list[Chunk], embeddings: list[list[float]]
) -> None:
    """Delete the document's old chunks from Chroma and Postgres, then add the new ones."""
    new_version = document.version + 1
    ingested_at = datetime.now(timezone.utc)
    chroma_ids = [f"{document.id}-v{new_version}-{chunk.chunk_index}" for chunk in chunks]

    vector_store.delete_document_chunks(document.id)
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))

    vector_store.add_chunks(
        ids=chroma_ids,
        texts=[chunk.text for chunk in chunks],
        embeddings=embeddings,
        metadatas=[_chunk_metadata(document, chunk, ingested_at) for chunk in chunks],
    )
    db.add_all(
        DocumentChunk(
            document_id=document.id,
            chroma_id=chroma_id,
            content=chunk.text,
            page_number=chunk.page_number,
            section_title=chunk.section_title,
            chunk_index=chunk.chunk_index,
            embedding=embedding,
            embedding_model=get_settings().embedding_model_id,
        )
        for chroma_id, chunk, embedding in zip(chroma_ids, chunks, embeddings)
    )
    document.version = new_version
    document.status = DocumentStatus.indexed
    document.last_indexed_at = ingested_at


def _chunk_metadata(document: Document, chunk: Chunk, ingested_at: datetime) -> dict[str, str | int]:
    metadata: dict[str, str | int] = {
        "document_id": str(document.id),
        "source_title": document.title,
        "source_url": document.source_url,
        "document_type": document.document_type.value,
        "section_title": chunk.section_title,
        "chunk_index": chunk.chunk_index,
        "ingested_at": ingested_at.isoformat(),
    }
    # Chroma does not accept None values, so web pages simply have no page_number.
    if chunk.page_number is not None:
        metadata["page_number"] = chunk.page_number
    return metadata


def _describe_error(exc: Exception) -> str:
    """A short, plain-English message for the ingestion log."""
    if isinstance(exc, READABLE_ERRORS + (IngestionError,)):
        return str(exc)
    if isinstance(exc, DailyQuotaError):
        return DAILY_QUOTA_MESSAGE
    if isinstance(exc, RateLimitError):
        return "The embedding provider's free-tier rate limit was reached. Wait a minute and retry."
    return f"Unexpected error: {type(exc).__name__}: {exc}"[:1000]
