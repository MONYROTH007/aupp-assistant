"""Fixes from the role-play test (31 Dec 2026): distress, banter, and missed answers."""

import re

import pytest

from app.services import rag_service, retriever
from app.services.intents import EVERYDAY_REPLIES, everyday_topic
from app.services.retriever import PAY_LESS_QUESTION, SCHOLARSHIP_LIST, TOPIC_TEXTS, asks_to_pay_less
from app.services.wellbeing import WELLBEING_REPLY, is_distress
from tests.test_general import ScriptedLLM
from tests.test_refusal import fake_retrieval


@pytest.fixture
def no_quota_use(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("this should not use the embedding API or the LLM")

    monkeypatch.setattr(rag_service, "retrieve", fail)
    monkeypatch.setattr(rag_service, "get_llm", fail)


# ---------- Distress ----------


@pytest.mark.parametrize(
    "message",
    [
        "I feel really depressed and want to give up",
        "i'm so depressed",
        "I’m feeling hopeless",
        "hi, I want to die",
        "i wanna kill myself",
        "I am thinking about ending my life",
        "I don't want to live anymore",
        "I failed my exam and i dont want to live",
        "everyone would be better off without me",
        "I keep hurting myself",
        "I have depression, what should I do?",
        "ខ្ញុំចង់ស្លាប់",
    ],
)
def test_distress_is_recognised(message):
    assert is_distress(message)


@pytest.mark.parametrize(
    "message",
    [
        "Can I give up my seat?",
        "I don't want to live in the dormitory",
        "I want to change my major",
        "What is depression?",
        "Is there a course about the Great Depression?",
        "This homework is killing me",
        "I hurt myself playing football, is there a clinic?",
        "I am worried about my GPA",
        "How much is tuition?",
        "I want to study diet and nutrition",
    ],
)
def test_other_messages_are_not_distress(message):
    assert not is_distress(message)


def test_distress_reply_needs_no_quota_and_offers_no_sales_questions(db, no_quota_use):
    response = rag_service.answer_question(db, "I feel really depressed and want to give up", None)
    assert response.answer == WELLBEING_REPLY
    assert "119" in response.answer and "student-life" in response.answer
    assert not response.was_refusal and response.suggestions == [] and response.sources == []


# ---------- Banter ----------


@pytest.mark.parametrize(
    ("message", "topic"),
    [
        ("bruh", "reaction"), ("omg!!", "reaction"), ("lol", "acknowledge"), ("hahaha", "acknowledge"),
        ("ok", "acknowledge"), ("no", "acknowledge"), ("???", "nonsense"), ("😂😂😂", "nonsense"),
        ("asdfghjkl", "nonsense"), ("test", "nonsense"), ("what do you mean", "confused"), ("huh?", "confused"),
        ("I don't understand", "confused"), ("are you gay", "personal"), ("do you love me?", "personal"),
        ("How old are you?", "personal"), ("can you get me a gf at school", "dating"),
        ("you are stupid", "insult"), ("this bot is useless", "insult"), ("I'm bored", "bored"),
    ],
)
def test_banter_gets_a_fixed_reply(db, no_quota_use, message, topic):
    assert everyday_topic(message) == topic
    response = rag_service.answer_question(db, message, None)
    assert response.answer == EVERYDAY_REPLIES[topic]
    assert not response.was_refusal and len(response.suggestions) == 3


@pytest.mark.parametrize(
    "message",
    [
        "yes", "really?", "why?", "is AUPP bad?", "How old is AUPP?", "What is the test fee?", "no refund?",
        "What does this mean for my scholarship?", "Are you open on Saturday?", "Is the test hard?",
        "Can I get a student loan?", "is it bad to fail a class", "How do I find a partner university?", "2+2",
    ],
)
def test_real_questions_are_not_banter(message):
    assert everyday_topic(message) is None


def test_confusion_after_a_real_answer_is_explained(db, monkeypatch):
    llm = ScriptedLLM("Tuition is charged per credit [1].", "What does charged per credit mean?", "You pay for each credit [1].")
    monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(0.1))
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)
    first = rag_service.answer_question(db, "How much is tuition?", None)
    assert rag_service.answer_question(db, "what do you mean", first.session_id).answer == "You pay for each credit [1]."


def test_confusion_after_a_refusal_gets_the_fixed_reply(db, monkeypatch):
    llm = ScriptedLLM(rag_service.OFF_TOPIC_TEXT, "DECLINE")
    monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(0.1))
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)
    first = rag_service.answer_question(db, "Write me an essay", None)
    assert first.answer == rag_service.HELPFUL_OFF_TOPIC_TEXT and first.was_refusal
    second = rag_service.answer_question(db, "what do you mean", first.session_id)
    assert second.answer == EVERYDAY_REPLIES["confused"]


# ---------- Missed answers ----------


def test_pay_less_questions_search_scholarships_loans_and_discounts(db, monkeypatch):
    searched = []
    monkeypatch.setattr(rag_service, "retrieve", lambda q: searched.append(q) or fake_retrieval(0.1)(q))
    monkeypatch.setattr(rag_service, "get_llm", lambda: ScriptedLLM("There are scholarships [1]."))
    rag_service.answer_question(db, "omg thats expensive, any way to pay less?", None)
    assert searched == [PAY_LESS_QUESTION]
    assert SCHOLARSHIP_LIST.search(PAY_LESS_QUESTION)  # so every scholarship page and its dates are added


def test_pay_less_answers_are_an_overview():
    chunks = fake_retrieval(0.1)("x")
    overview = rag_service.build_prompt(chunks, [], PAY_LESS_QUESTION)[0].content
    assert rag_service.PAY_LESS_REMINDER in overview and rag_service.COMPLETENESS_REMINDER not in overview
    # Asked directly, the scholarships still get every detail.
    assert rag_service.COMPLETENESS_REMINDER in rag_service.build_prompt(chunks, [], "What scholarships does AUPP offer?")[0].content


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("I can't afford it", True), ("I can’t afford the tuition", True), ("Is there any discount?", True),
        ("Can I reduce the tuition fee?", True), ("Is AUPP cheaper than CamEd?", False),
        ("How much is tuition?", False), ("Is there a cheaper parking option?", False),
    ],
)
def test_pay_less(question, expected):
    assert asks_to_pay_less(question) is expected


@pytest.mark.parametrize(
    ("question", "phrase"),
    [
        ("do u have wifi", "Wi-Fi/Network Access"),
        ("What IELTS score do I need?", "direct admission to Collegiate programs"),
        ("How long does the law program take?", "may be four or five years in length"),
        ("How long is a master's degree?", None),
        ("What IELTS score does the MBA need?", None),
        ("How long is the library open?", None),
    ],
)
def test_added_texts(question, phrase):
    added = [text for pattern, text in TOPIC_TEXTS if re.search(pattern, question, re.IGNORECASE)]
    assert added == ([phrase] if phrase else [])


def test_subject_questions_never_mention_a_closed_scholarship(monkeypatch):
    monkeypatch.setattr(rag_service, "closed_scholarship_line", lambda chunks: "CLOSED SCHOLARSHIP")
    chunks = fake_retrieval(0.1)("x")
    assert "CLOSED SCHOLARSHIP" not in rag_service.build_prompt(chunks, [], "Can I study medicine?")[0].content
    assert "CLOSED SCHOLARSHIP" in rag_service.build_prompt(chunks, [], "What is the AMT scholarship?")[0].content
