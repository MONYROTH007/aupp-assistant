"""Small talk (greetings, thanks, goodbyes): a fixed reply and three suggested
questions, without the embedding API or the LLM."""

from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db
from app.main import app
from app.routers import chat
from app.services import answer_cache, rag_service
from app.services.intents import REPLIES, SUGGESTED_QUESTIONS, detect_small_talk, small_talk_intent


@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("hi", "greeting"),
        ("Hello!", "greeting"),
        ("hey there 👋", "greeting"),
        ("Good morning", "greeting"),
        ("  HELLO   AUPP assistant ", "greeting"),
        ("សួស្តី", "greeting"),
        ("thanks", "thanks"),
        ("Thank you so much!", "thanks"),
        ("ok thanks", "thanks"),
        ("great, thank you very much", "thanks"),
        ("thanks for the help", "thanks"),
        ("អរគុណច្រើន", "thanks"),
        ("អរគុណ​ច្រើន", "thanks"),  # with a zero-width space, as Khmer keyboards often type
        ("bye", "goodbye"),
        ("Goodbye!", "goodbye"),
        ("ok bye for now", "goodbye"),
        ("see you later", "goodbye"),
    ],
)
def test_small_talk_is_recognised(message, intent):
    assert small_talk_intent(message) == intent


@pytest.mark.parametrize(
    "message",
    [
        "Hi, how much is tuition?",
        "Thanks! What scholarships does AUPP offer?",
        "hello what programs do you have",
        "history of AUPP",  # contains "hi", but not as a word
        "Is AUPP a good university? thanks",
        "ok",
        "",
        "   ",
        "!!!",
    ],
)
def test_real_questions_are_not_small_talk(message):
    assert small_talk_intent(message) is None


def test_reply_has_three_different_suggested_questions():
    small_talk = detect_small_talk("Hello!")
    assert small_talk.reply == REPLIES["greeting"]
    assert len(small_talk.suggestions) == 3
    assert len(set(small_talk.suggestions)) == 3
    assert set(small_talk.suggestions) <= set(SUGGESTED_QUESTIONS)


@pytest.fixture
def no_quota_use(monkeypatch):
    """Fail the test if small talk reaches retrieval (embedding) or the LLM."""

    def fail(*args, **kwargs):
        raise AssertionError("small talk should not use the embedding API or the LLM")

    monkeypatch.setattr(rag_service, "retrieve", fail)
    monkeypatch.setattr(rag_service, "get_llm", fail)


@pytest.fixture
def client(db):
    # Without `with`, TestClient skips the startup code (which could start a real restore).
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_chat_answers_small_talk_without_quota(client, no_quota_use):
    response = client.post("/api/chat", json={"message": "Thank you!"})
    assert response.status_code == 200
    data = response.json()
    assert data["answer"] == REPLIES["thanks"]
    assert data["sources"] == []
    assert data["was_refusal"] is False
    assert len(data["suggestions"]) == 3


def test_stream_sends_suggestions_before_done(db, monkeypatch, no_quota_use):
    # The stream opens its own database session; give it the test's rolled-back one.
    monkeypatch.setattr(chat, "SessionLocal", lambda: nullcontext(db))
    events = list(chat._answer_events(chat.ChatRequest(message="Hi!")))
    names = [event.split("\n", 1)[0].removeprefix("event: ") for event in events]

    assert names[0] == "session"
    assert names[-3:] == ["sources", "suggestions", "done"]
    assert set(names[1:-3]) == {"token"}


def test_question_after_hello_still_uses_the_answer_cache(db, monkeypatch, no_quota_use):
    """"Hi", then a question: the question is still the first real question,
    so a cached answer for it is reused (no embedding, no LLM)."""
    answer_cache.put("How much is tuition?", "Tuition is charged per credit [1].", [])
    hello = rag_service.answer_question(db, "Hi", None)

    response = rag_service.answer_question(db, "How much is tuition?", hello.session_id)

    assert response.answer == "Tuition is charged per credit [1]."
    assert response.suggestions == []
