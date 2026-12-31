"""Khmer questions get a fixed reply asking for English (agreed 23 Dec 2026):
no embedding, no LLM, and counted as a refusal."""

from contextlib import nullcontext

import pytest

from app.routers import chat
from app.schemas import ChatRequest
from app.services import rag_service
from app.services.intents import KHMER_REPLY, SUGGESTED_QUESTIONS, is_khmer
from tests.test_refusal import FakeLLM, fake_retrieval

KHMER_QUESTION = "តើថ្លៃសិក្សានៅ AUPP ប៉ុន្មាន?"  # How much is tuition at AUPP?


def no_retrieval(*args, **kwargs):
    raise AssertionError("A Khmer question must not use an embedding")


@pytest.mark.parametrize("message", [KHMER_QUESTION, "អាហារូបករណ៍", "តើ AUPP មានកម្មវិធី MBA ទេ?"])
def test_khmer_is_recognised(message):
    assert is_khmer(message)


@pytest.mark.parametrize(
    "message",
    ["How much is tuition?", "What does អាហារូបករណ៍ mean at AUPP?", "学费多少?", "2027", "", "?!"],
)
def test_other_messages_are_not_khmer(message):
    assert not is_khmer(message)


def test_khmer_question_gets_the_fixed_reply(db, monkeypatch):
    monkeypatch.setattr(rag_service, "retrieve", no_retrieval)

    response = rag_service.answer_question(db, KHMER_QUESTION, None)

    assert response.answer == KHMER_REPLY
    assert response.was_refusal
    assert response.sources == []
    assert len(response.suggestions) == 3
    assert set(response.suggestions) <= set(SUGGESTED_QUESTIONS)


def test_khmer_greeting_still_gets_a_greeting(db, monkeypatch):
    monkeypatch.setattr(rag_service, "retrieve", no_retrieval)

    response = rag_service.answer_question(db, "សួស្តី", None)

    assert response.intent == "greeting"
    assert not response.was_refusal


def test_stream_sends_the_same_reply(db, monkeypatch):
    monkeypatch.setattr(rag_service, "retrieve", no_retrieval)
    monkeypatch.setattr(chat, "SessionLocal", lambda: nullcontext(db))

    events = list(chat._answer_events(ChatRequest(message=KHMER_QUESTION)))
    names = [event.split("\n", 1)[0].removeprefix("event: ") for event in events]

    assert names[0] == "session"
    assert names[-3:] == ["sources", "suggestions", "done"]
    assert "error" not in names


def test_english_question_after_khmer_is_answered_as_a_first_question(db, monkeypatch):
    llm = FakeLLM("Tuition is charged per credit [1].")
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)
    monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(0.1))
    first = rag_service.answer_question(db, KHMER_QUESTION, None)

    response = rag_service.answer_question(db, "How much is it?", first.session_id)

    assert not response.was_refusal
    assert llm.calls == 1  # the answer only: no call to rewrite the question
