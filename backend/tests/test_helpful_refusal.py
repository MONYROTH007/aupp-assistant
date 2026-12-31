"""A refusal is never a dead end (agreed 16 Dec 2026): the threshold refusal
adds where to get help, and every refusal offers three suggested questions.
Refusals are still counted as refusals. (Declined general questions: see test_general.py.)"""

from contextlib import nullcontext

import pytest

from app.routers import chat
from app.schemas import ChatRequest
from app.seed_sources import SEED_SOURCES
from app.services import rag_service
from app.services.intents import SUGGESTED_QUESTIONS
from tests.test_refusal import FakeLLM, fake_retrieval


@pytest.fixture
def threshold():
    from app.config import get_settings

    return get_settings().retrieval_max_distance


def test_contact_link_is_an_indexed_seed_source():
    assert rag_service.CONTACT_URL in {source.url for source in SEED_SOURCES}
    assert f"]({rag_service.CONTACT_URL})" in rag_service.HELPFUL_REFUSAL_TEXT


def test_far_question_gets_help_and_suggestions(db, monkeypatch, threshold):
    llm = FakeLLM("DECLINE")
    monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(threshold + 0.1))
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)

    response = rag_service.answer_question(db, "What is the capital of France?", None)

    assert response.was_refusal
    assert len(response.suggestions) == 3
    assert set(response.suggestions) <= set(SUGGESTED_QUESTIONS)
    assert response.intent is None  # a refusal, not a fixed reply
    assert llm.calls == 1  # only to ask whether it is a simple general question


@pytest.mark.parametrize("llm_reply", [rag_service.REFUSAL_TEXT, rag_service.OFF_TOPIC_TEXT])
def test_llm_refusals_also_get_suggestions(db, monkeypatch, threshold, llm_reply):
    llm = FakeLLM(llm_reply)
    monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(threshold - 0.1))
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)

    response = rag_service.answer_question(db, "Something AUPP doesn't say", None)

    assert response.was_refusal
    # The fixed text, then what the assistant can help with (31 Dec 2026).
    assert response.answer == rag_service.helpful_refusal(llm_reply)
    assert response.answer.startswith(llm_reply[:60])
    assert len(response.suggestions) == 3
    assert llm.calls == 1  # the question names AUPP, so no general answer is tried


def test_answers_get_no_suggestions(db, monkeypatch, threshold):
    monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(threshold - 0.1))
    monkeypatch.setattr(rag_service, "get_llm", lambda: FakeLLM("Tuition is charged per credit [1]."))

    response = rag_service.answer_question(db, "How much is tuition?", None)

    assert not response.was_refusal
    assert response.suggestions == []


def test_stream_sends_suggestions_after_a_refusal(db, monkeypatch, threshold):
    monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(threshold + 0.1))
    monkeypatch.setattr(rag_service, "get_llm", lambda: FakeLLM("DECLINE"))
    # The stream opens its own database session; give it the test's rolled-back one.
    monkeypatch.setattr(chat, "SessionLocal", lambda: nullcontext(db))

    events = list(chat._answer_events(ChatRequest(message="What is the capital of France?")))
    names = [event.split("\n", 1)[0].removeprefix("event: ") for event in events]

    assert names[-3:] == ["sources", "suggestions", "done"]
    assert '"intent": null' in events[-1]
