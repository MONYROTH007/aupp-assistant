"""Questions about the assistant itself: a reply built from real data (index
size, last update, the latest evaluation), without the embedding API or the
LLM, marked with intent "about_assistant" so analytics can count them."""

import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models import ChatMessage, Document, DocumentStatus, DocumentType, MessageIntent, MessageRole
from app.services import answer_cache, assistant_info, rag_service
from app.services.dates import CAMBODIA_TIME
from app.services.intents import about_topic


@pytest.mark.parametrize(
    ("message", "topic"),
    [
        ("Who are you?", "about"),
        ("what are you", "about"),
        ("Hi, what can you do?", "about"),
        ("What can you help me with?", "about"),
        ("Are you a bot?", "about"),
        ("help", "about"),
        ("Is this accurate?", "accuracy"),
        ("How reliable are your answers?", "accuracy"),
        ("Can I trust you?", "accuracy"),
        ("Do you make mistakes?", "accuracy"),
        ("Where does your information come from?", "sources"),
        ("Where do you get your data from?", "sources"),
        ("What's your source?", "sources"),
        ("How up-to-date is your information?", "freshness"),
        ("Is this up to date?", "freshness"),
        ("When was this last updated?", "freshness"),
        ("How old is your data?", "freshness"),
    ],
)
def test_questions_about_the_assistant_are_recognised(message, topic):
    assert about_topic(message) == topic


@pytest.mark.parametrize(
    "message",
    [
        "What can you tell me about tuition?",
        "Is the tuition accurate?",
        "What is AUPP?",
        "Who is the president of AUPP?",
        "How old is it?",  # after a question about AUPP: AUPP's age
        "Are you open on Sunday?",
        "Where does the scholarship money come from?",
        "",
    ],
)
def test_aupp_questions_are_not_about_the_assistant(message):
    assert about_topic(message) is None


def add_indexed_document(db, indexed_at: datetime) -> Document:
    document = Document(
        title="Pytest page",
        source_url=f"https://example.com/pytest-{uuid.uuid4().hex[:8]}",
        document_type=DocumentType.webpage,
        status=DocumentStatus.indexed,
        last_indexed_at=indexed_at,
    )
    db.add(document)
    db.flush()
    return document


def test_reply_uses_the_real_document_count_and_date(db):
    before = assistant_info.index_stats(db)
    # Later than any real document, so it becomes the latest update.
    indexed_at = datetime(2099, 1, 2, 3, 0, tzinfo=CAMBODIA_TIME)
    add_indexed_document(db, indexed_at)
    # Not indexed: not counted.
    failed = add_indexed_document(db, indexed_at + timedelta(days=1))
    failed.status = DocumentStatus.failed
    db.flush()

    stats = assistant_info.index_stats(db)
    assert stats.documents == before.documents + 1
    assert stats.web_pages == before.web_pages + 1
    assert stats.last_indexed == indexed_at.date()

    reply = assistant_info.about_reply(db, "freshness")
    assert "2 January 2099" in reply
    assert f"{stats.documents} official AUPP document" in reply


def test_accuracy_reply_quotes_the_dated_evaluation(db):
    reply = assistant_info.about_reply(db, "accuracy")
    eval_ = assistant_info.EVAL
    assert f"{eval_.run_on.day} {eval_.run_on:%B %Y}" in reply  # "15 December 2026"
    assert f"{eval_.retrieval_hits} of {eval_.answerable}" in reply
    assert f"{eval_.refusals_correct} of {eval_.questions}" in reply


@pytest.mark.parametrize("topic", ["about", "accuracy", "sources", "freshness"])
def test_every_reply_states_the_limitations(db, topic):
    reply = assistant_info.about_reply(db, topic)
    assert "English only" in reply
    assert "I can be wrong" in reply
    assert "with the official AUPP website or the relevant AUPP office" in reply


@pytest.fixture
def no_quota_use(monkeypatch):
    """Fail the test if the question reaches retrieval (embedding) or the LLM."""

    def fail(*args, **kwargs):
        raise AssertionError("should not use the embedding API or the LLM")

    monkeypatch.setattr(rag_service, "retrieve", fail)
    monkeypatch.setattr(rag_service, "get_llm", fail)


def test_reply_is_marked_for_analytics_without_quota(db, no_quota_use):
    response = rag_service.answer_question(db, "Who are you?", None)

    assert response.sources == []
    assert not response.was_refusal
    assert response.suggestions == []
    saved = db.get(ChatMessage, response.message_id)
    assert saved.intent == MessageIntent.about_assistant
    # How analytics can count them:
    count = db.scalar(
        select(func.count()).select_from(ChatMessage).where(ChatMessage.intent == MessageIntent.about_assistant)
    )
    assert count >= 1


def test_small_talk_is_marked_too(db, no_quota_use):
    response = rag_service.answer_question(db, "Thanks!", None)
    assert db.get(ChatMessage, response.message_id).intent == MessageIntent.thanks


def test_ordinary_answers_and_questions_are_not_marked(db, no_quota_use):
    answer_cache.put("How much is tuition?", "Tuition is charged per credit [1].", [])
    response = rag_service.answer_question(db, "How much is tuition?", None)

    assert db.get(ChatMessage, response.message_id).intent is None
    question = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == response.session_id, ChatMessage.role == MessageRole.user)
    ).one()
    assert question.intent is None


def test_question_after_who_are_you_still_uses_the_answer_cache(db, no_quota_use):
    answer_cache.put("How much is tuition?", "Tuition is charged per credit [1].", [])
    first = rag_service.answer_question(db, "Who are you?", None)

    response = rag_service.answer_question(db, "How much is tuition?", first.session_id)

    assert response.answer == "Tuition is charged per credit [1]."
