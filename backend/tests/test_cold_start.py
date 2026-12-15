"""After a restart, chat waits until the vector index is restored.

Render's free server starts with an empty disk and copies the saved vectors
back from Postgres (about 90 s there). Questions in that time get a 503
"starting up" instead of an answer from a half-filled index, and
/api/health says "starting" so the website can wait for "ok".
"""

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db
from app.main import app
from app.routers import chat
from app.services import ingestion, rag_service


@pytest.fixture
def client(db):
    # Without `with`, TestClient skips the startup code (which could start a real restore).
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def restoring():
    """Pretend the index is being restored, as just after a restart."""
    ingestion._restoring.set()
    yield
    ingestion._restoring.clear()


@pytest.fixture
def no_answers(monkeypatch):
    """Fail the test if a question reaches the RAG pipeline."""

    def fail(*args, **kwargs):
        raise AssertionError("the question should not have been answered")

    monkeypatch.setattr(rag_service, "answer_question", fail)
    monkeypatch.setattr(rag_service, "start_turn", fail)


def test_health_says_starting_while_restoring(client, restoring):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "starting"


@pytest.mark.parametrize("path", ["/api/chat", "/api/chat/stream"])
def test_chat_waits_while_restoring(client, restoring, no_answers, path):
    response = client.post(path, json={"message": "When was AUPP founded?"})
    assert response.status_code == 503
    assert response.json()["detail"] == chat.STARTING_MESSAGE


def test_chat_works_during_an_ordinary_job():
    """An admin's upload holds the job slot but doesn't set the restoring flag:
    the rest of the index is complete, so questions are still answered."""
    assert ingestion.try_start_job()
    try:
        assert not ingestion.is_restoring()
        chat._check_ready()  # does not raise
    finally:
        ingestion.release_job()


def test_restore_clears_the_flag_before_ingesting_missing_documents(monkeypatch):
    seen_during_job = []
    monkeypatch.setattr(ingestion, "restore_index", lambda db: [])

    def fake_run_job(document_ids):
        seen_during_job.append(ingestion.is_restoring())
        ingestion.release_job()

    monkeypatch.setattr(ingestion, "run_job", fake_run_job)
    assert ingestion.try_start_job()
    ingestion._restoring.set()

    ingestion._restore_then_ingest()

    assert seen_during_job == [False]
    assert not ingestion.is_restoring()
    assert not ingestion.job_is_running()


def test_failed_restore_clears_the_flag(monkeypatch):
    def broken_restore(db):
        raise RuntimeError("database unreachable")

    monkeypatch.setattr(ingestion, "restore_index", broken_restore)
    assert ingestion.try_start_job()
    ingestion._restoring.set()

    ingestion._restore_then_ingest()

    # Chat is not blocked for ever; /api/health reports the real chunk count.
    assert not ingestion.is_restoring()
    assert not ingestion.job_is_running()
