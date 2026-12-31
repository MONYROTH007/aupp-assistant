"""Uploading an FAQ list (CSV from the AUPP Student Portal): POST /api/documents/upload-faq.

The background indexing job is replaced by a recorder, so these tests check
only the upload itself: the checks, the stored file and replacing by title.
Parsing and cleaning are tested in test_faq_processor.py.
(Non-admins are refused: see ADMIN_ROUTES in test_admin_auth.py.)
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import Settings
from app.dependencies import get_db
from app.main import app
from app.models import Document, DocumentFile, DocumentStatus, DocumentType, UserRole
from app.routers import documents
from app.services import faq_processor, ingestion
from tests.test_admin_auth import bearer, make_user

CSV = "﻿Question,Answer,Topics\r\nHow do I reset my password?,Email studentsupport@aupp.edu.kh,IT\r\n".encode()
TITLE = "Pytest Student Portal FAQ"


@pytest.fixture(autouse=True)
def no_approved_names(monkeypatch) -> None:
    """These tests must not depend on FAQ_APPROVED_NAMES in the developer's .env."""
    monkeypatch.setattr(faq_processor, "get_settings", lambda: Settings(faq_approved_names=""))


@pytest.fixture
def jobs(monkeypatch) -> list[list]:
    """The document ids each started job was given (the job itself isn't run)."""
    started: list[list] = []

    def record_job(document_ids):
        started.append(document_ids)
        ingestion.release_job()

    monkeypatch.setattr(ingestion, "run_job", record_job)
    return started


@pytest.fixture
def admin_client(db):
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    client.headers.update(bearer(make_user(db, UserRole.admin)))
    yield client
    app.dependency_overrides.clear()


# Portal addresses used only by these tests. The real lists (faq_processor.PORTAL_LISTS)
# may already belong to FAQs in the developer's database, and each link can be used once.
FAQS_LIST = "https://aupp.sharepoint.com/sites/Student_Portal/Lists/Pytest%20FAQs/AllItems.aspx"
ADVISING_LIST = "https://aupp.sharepoint.com/sites/Student_Portal/Lists/Pytest%20Advising%20FAQs/AllItems.aspx"


def upload(client, data: bytes = CSV, title: str = TITLE, filename: str = "FAQs.csv", source_url: str = FAQS_LIST):
    return client.post(
        "/api/documents/upload-faq",
        files={"file": (filename, data, "text/csv")},
        data={"title": title, "source_url": source_url},
    )


def faq_documents(db, title: str = TITLE) -> list[Document]:
    return list(db.scalars(select(Document).where(func.lower(Document.title) == title.lower())).all())


def test_upload_stores_the_csv_and_starts_indexing(admin_client, db, jobs):
    response = upload(admin_client)

    assert response.status_code == 202
    [document] = faq_documents(db)
    assert document.document_type == DocumentType.faq
    assert document.status == DocumentStatus.pending
    assert document.file.data == CSV  # stored as sent, for the startup restore
    assert document.file.content_type == "text/csv"
    assert document.file.filename == "FAQs.csv"
    assert jobs == [[document.id]]
    assert response.json()["document_ids"] == [str(document.id)]


def test_same_title_replaces_the_faq(admin_client, db, jobs):
    upload(admin_client)
    new_csv = b"Question,Answer,Topics\nWhere is the library?,Building A,Campus\n"

    response = upload(admin_client, data=new_csv, title=TITLE.upper(), filename="FAQs (1).csv")

    assert response.status_code == 202
    [document] = faq_documents(db)  # still one document
    assert document.title == TITLE.upper()
    assert document.file.data == new_csv
    assert document.file.filename == "FAQs (1).csv"
    assert db.scalar(select(func.count()).select_from(DocumentFile).where(DocumentFile.document_id == document.id)) == 1
    assert jobs == [[document.id], [document.id]]


def test_different_titles_are_different_documents(admin_client, db, jobs):
    upload(admin_client, title=TITLE)
    upload(admin_client, title="Pytest Academic Advising FAQ", source_url=ADVISING_LIST)
    assert len(faq_documents(db)) == 1
    assert len(faq_documents(db, "Pytest Academic Advising FAQ")) == 1


def test_stored_csv_is_not_served(admin_client, db, jobs):
    """Answers cite the portal list; the raw export (portal-only paths) stays private."""
    upload(admin_client)
    [document] = faq_documents(db)
    assert TestClient(app).get(f"/api/documents/{document.id}/file").status_code == 404


# ---------- The portal link answers cite (task 3) ----------


def test_faq_cites_the_chosen_portal_list(admin_client, db, jobs):
    upload(admin_client, source_url=f"  {ADVISING_LIST} ")
    [document] = faq_documents(db)
    assert document.source_url == ADVISING_LIST


@pytest.mark.parametrize(
    "url",
    [
        "https://www.aupp.edu.kh/faq/",
        "http://aupp.sharepoint.com/sites/Student_Portal/Lists/FAQs/AllItems.aspx",
        "https://aupp.sharepoint.com.evil.example/x",
        "https://aupp.sharepoint.com/sites/Student Portal/x",
        "",
    ],
)
def test_link_must_be_on_the_student_portal(admin_client, db, jobs, url):
    response = upload(admin_client, source_url=url)
    assert response.status_code in (400, 422)
    if response.status_code == 400:
        assert response.json()["detail"] == faq_processor.NOT_A_PORTAL_URL
    assert faq_documents(db) == []


def test_each_faq_list_needs_its_own_link(admin_client, db, jobs):
    upload(admin_client, title=TITLE, source_url=FAQS_LIST)

    response = upload(admin_client, title="Pytest Academic Advising FAQ", source_url=FAQS_LIST)

    assert response.status_code == 409
    assert TITLE in response.json()["detail"]
    assert faq_documents(db, "Pytest Academic Advising FAQ") == []
    assert not ingestion.job_is_running()


def test_re_upload_with_a_new_link_refreshes_the_index_entries(admin_client, db, jobs, monkeypatch):
    upload(admin_client, source_url=FAQS_LIST)
    [document] = faq_documents(db)
    removed = []
    monkeypatch.setattr(ingestion.vector_store, "delete_document_chunks", removed.append)
    ingestion.answer_cache.put("cached question", "cached answer", [])

    upload(admin_client, source_url=ADVISING_LIST)

    assert document.source_url == ADVISING_LIST
    # Taken out of Chroma, so the job puts them back with the new link (no re-embedding).
    assert removed == [document.id]
    assert ingestion.answer_cache.size() == 0


def test_re_upload_with_the_same_link_keeps_the_index_entries(admin_client, db, jobs, monkeypatch):
    upload(admin_client)
    removed = []
    monkeypatch.setattr(ingestion.vector_store, "delete_document_chunks", removed.append)
    upload(admin_client)
    assert removed == []


@pytest.mark.parametrize(
    ("data", "title", "filename", "status", "message"),
    [
        (CSV, TITLE, "faq.pdf", 400, documents.NOT_A_CSV),
        (CSV, "   ", "FAQs.csv", 400, documents.NEED_TITLE),
        ("Question\n".encode("utf-16"), TITLE, "FAQs.csv", 400, faq_processor.NOT_UTF8),
        (b" \r\n", TITLE, "FAQs.csv", 400, faq_processor.EMPTY_FILE),
        (b"x" * (documents.MAX_FAQ_UPLOAD_MB * 1024 * 1024 + 1), TITLE, "FAQs.csv", 413, None),
    ],
)
def test_bad_uploads_are_refused(admin_client, db, jobs, data, title, filename, status, message):
    response = upload(admin_client, data=data, title=title, filename=filename)

    assert response.status_code == status
    if message:
        assert response.json()["detail"] == message
    assert faq_documents(db) == []
    assert jobs == []
    assert not ingestion.job_is_running()


def test_missing_title_is_refused(admin_client, jobs):
    response = admin_client.post("/api/documents/upload-faq", files={"file": ("FAQs.csv", CSV, "text/csv")})
    assert response.status_code == 422
    assert jobs == []


def test_upload_waits_for_a_running_job(admin_client, db, jobs):
    assert ingestion.try_start_job()
    try:
        assert upload(admin_client).status_code == 409
    finally:
        ingestion.release_job()
    assert faq_documents(db) == []


def test_rows_naming_a_person_reject_the_upload(admin_client, db, jobs):
    csv_bytes = (
        b"Question,Answer,Topics\n"
        b"Who signs my form?,Please contact Mr. Bora in Room 101.,Registration\n"
        b"How do I reset my password?,Email studentsupport@aupp.edu.kh,IT\n"
    )
    response = upload(admin_client, data=csv_bytes)

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail.startswith("Not imported: 1 row names a person or gives a personal phone number.")
    assert 'Row 2, "Who signs my form?": names a person ("Mr. Bora")' in detail
    assert "Row 3" not in detail  # the office email is fine
    assert faq_documents(db) == []  # nothing stored
    assert jobs == []
    assert not ingestion.job_is_running()


def test_upload_reports_skipped_rows(admin_client, jobs):
    csv_bytes = b"Question,Answer\nWhere is the library?,Building A\n,An answer without a question\nA question?,\n"
    response = upload(admin_client, data=csv_bytes)
    assert response.status_code == 202
    assert response.json()["message"] == (
        f'Uploaded "{TITLE}": 1 question. 2 rows skipped (empty question or answer). Indexing has started.'
    )


def test_stored_faq_gives_one_chunk_per_row(admin_client, db, jobs):
    """What the indexing job will embed (the job itself needs the embedding API)."""
    upload(admin_client)
    [document] = faq_documents(db)

    [chunk] = ingestion.load_chunks(document)

    assert chunk.text == "Q: How do I reset my password?\nA: Email studentsupport@aupp.edu.kh"
    assert chunk.section_title == f"{TITLE} > IT > How do I reset my password?"
