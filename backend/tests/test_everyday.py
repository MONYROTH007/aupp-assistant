"""Everyday questions (date, time, "how are you", jokes, compliments): a fixed
reply, without the embedding API or the LLM."""

from datetime import datetime

import pytest

from app.services import answer_cache, intents, rag_service
from app.services.dates import CAMBODIA_TIME
from app.services.intents import EVERYDAY_REPLIES, everyday_reply, everyday_topic

NOW = datetime(2026, 12, 31, 13, 5, tzinfo=CAMBODIA_TIME)


@pytest.mark.parametrize(
    ("message", "topic"),
    [
        ("What day is it today?", "today"),
        ("what day is it", "today"),
        ("What is today's date?", "today"),
        ("What’s the date today?", "today"),
        ("What is the date?", "today"),
        ("Hi, can you tell me what day it is?", "today"),
        ("what year is it now", "today"),
        ("What day is tomorrow?", "tomorrow"),
        ("what was yesterday's date?", "yesterday"),
        ("What time is it?", "time"),
        ("what's the time now", "time"),
        ("How are you?", "how_are_you"),
        ("Hello, how are you today?", "how_are_you"),
        ("Nice to meet you!", "meeting"),
        ("Can you help me?", "help"),
        ("I need help", "help"),
        ("Tell me a joke", "joke"),
        ("You are very helpful!", "compliment"),
        ("Good job", "compliment"),
    ],
)
def test_everyday_questions_are_recognised(message, topic):
    assert everyday_topic(message) == topic


@pytest.mark.parametrize(
    "message",
    [
        "What day does the semester start?",
        "What is the date of the final exam?",
        "What time does the library open today?",
        "Is AUPP open today?",
        "Is today a holiday?",
        "Can you help me apply?",
        "I need help with tuition",
        "How are you different from other universities?",
        "What is today's weather?",
        "What is the capital of France?",
        "What day is orientation?",
        "What is tomorrow's class schedule?",
        "",
    ],
)
def test_other_questions_go_through_the_normal_pipeline(message):
    assert everyday_topic(message) is None


def test_the_date_may_be_about_an_earlier_question():
    """"When is orientation?" then "What is the date?" asks for orientation's date."""
    assert everyday_topic("What is the date?", after_question=True) is None
    assert everyday_topic("What is the time?", after_question=True) is None
    assert everyday_topic("What is the date today?", after_question=True) == "today"
    assert everyday_topic("What day is it today?", after_question=True) == "today"


def test_dates_and_time_in_the_reply():
    assert "Today is Thursday, 31 December 2026" in everyday_reply("today", NOW)
    assert "Tomorrow is Friday, 1 January 2027" in everyday_reply("tomorrow", NOW)
    assert "Yesterday was Wednesday, 30 December 2026" in everyday_reply("yesterday", NOW)
    assert "1:05 PM" in everyday_reply("time", NOW)
    midnight = datetime(2026, 12, 31, 0, 30, tzinfo=CAMBODIA_TIME)
    assert "12:30 AM" in everyday_reply("time", midnight)


@pytest.fixture
def no_quota_use(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("everyday questions should not use the embedding API or the LLM")

    monkeypatch.setattr(rag_service, "retrieve", fail)
    monkeypatch.setattr(rag_service, "get_llm", fail)


def test_chat_answers_the_date_the_same_way_every_time(db, monkeypatch, no_quota_use):
    monkeypatch.setattr(intents, "now_in_cambodia", lambda: NOW)
    first = rag_service.answer_question(db, "What day is it today?", None)
    second = rag_service.answer_question(db, "What day is it today?", first.session_id)

    assert first.answer == second.answer == everyday_reply("today", NOW)
    assert first.was_refusal is False
    assert first.sources == []
    assert first.intent == "everyday"  # saved, so the database accepts the value
    assert len(first.suggestions) == 3


def test_question_after_an_everyday_one_still_uses_the_answer_cache(db, no_quota_use):
    answer_cache.put("How much is tuition?", "Tuition is charged per credit [1].", [])
    hello = rag_service.answer_question(db, "How are you?", None)
    assert hello.answer == EVERYDAY_REPLIES["how_are_you"]

    response = rag_service.answer_question(db, "How much is tuition?", hello.session_id)

    assert response.answer == "Tuition is charged per credit [1]."
