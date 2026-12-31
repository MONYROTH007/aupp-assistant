"""Labelled general answers: only for questions that are not about AUPP, always
labelled, never with AUPP sources."""

from contextlib import nullcontext

import pytest

from app.config import get_settings
from app.routers import chat
from app.schemas import ChatRequest
from app.services import rag_service
from app.services.retry import DailyQuotaError, RateLimitError
from app.services.general import DECLINE, GENERAL_LABEL, GENERAL_PROMPT, MAX_ANSWER_CHARS, general_answer
from tests.test_refusal import fake_retrieval

QUESTION = "What is the capital of France?"
PARIS = "The capital of France is Paris."
LABELLED = f"{GENERAL_LABEL}\n\n{PARIS}"


class ScriptedLLM:
    """Gives its replies in order, and keeps the prompts it was sent. An exception is raised."""

    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.prompts = []

    def generate(self, prompt) -> str:
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def stream(self, prompt):
        text = self.generate(prompt)
        for start in range(0, len(text), 7):  # pieces that don't end at word boundaries
            yield text[start : start + 7]


@pytest.fixture
def setup(monkeypatch):
    def _setup(offset: float, *replies) -> ScriptedLLM:
        llm = ScriptedLLM(*replies)
        distance = get_settings().retrieval_max_distance + offset
        monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(distance))
        monkeypatch.setattr(rag_service, "get_llm", lambda: llm)
        return llm

    return _setup


FAR, CLOSE = 0.1, -0.1


def assert_labelled(response) -> None:
    assert response.answer == LABELLED
    assert response.sources == []
    assert response.was_refusal is False
    assert response.intent == "general"
    assert len(response.suggestions) == 3


def test_far_question_gets_a_labelled_answer(db, setup):
    llm = setup(FAR, PARIS)
    assert_labelled(rag_service.answer_question(db, QUESTION, None))
    assert len(llm.prompts) == 1


@pytest.mark.parametrize("refusal", [rag_service.OFF_TOPIC_TEXT, rag_service.REFUSAL_TEXT])
def test_question_the_llm_refuses_gets_a_labelled_answer(db, setup, refusal):
    llm = setup(CLOSE, refusal, PARIS)
    assert_labelled(rag_service.answer_question(db, QUESTION, None))
    assert llm.prompts[1][0].content == GENERAL_PROMPT


@pytest.mark.parametrize("second", [DECLINE, RuntimeError("busy"), "", "x" * (MAX_ANSWER_CHARS + 1), "AUPP is great."])
def test_declined_or_failed_general_answers_are_refusals(db, setup, second):
    setup(CLOSE, rag_service.OFF_TOPIC_TEXT, second)
    response = rag_service.answer_question(db, "Write me an essay", None)
    assert response.answer == rag_service.HELPFUL_OFF_TOPIC_TEXT
    assert response.was_refusal and response.intent is None

    setup(FAR, second)
    response = rag_service.answer_question(db, "Write me an essay", None)
    assert response.answer == rag_service.HELPFUL_REFUSAL_TEXT
    assert response.was_refusal and response.intent is None


def test_aupp_questions_never_get_a_general_answer(db, setup):
    # The LLM is not even asked when AUPP is named.
    llm = setup(FAR)
    assert general_answer(llm, "Who founded AUPP?") is None
    assert rag_service.answer_question(db, "Who founded AUPP?", None).was_refusal
    assert llm.prompts == []

    # Not named: the general prompt declines it, and the refusal is unchanged.
    setup(CLOSE, rag_service.REFUSAL_TEXT, DECLINE)
    response = rag_service.answer_question(db, "Is there a swimming pool?", None)
    assert response.answer == rag_service.HELPFUL_REFUSAL_TEXT and response.was_refusal


def stream(db, monkeypatch, question: str) -> tuple[str, list[str]]:
    import json

    monkeypatch.setattr(chat, "SessionLocal", lambda: nullcontext(db))
    events = list(chat._answer_events(ChatRequest(message=question)))
    tokens = [json.loads(e.split("data: ", 1)[1])["token"] for e in events if e.startswith("event: token")]
    return "".join(tokens), events


@pytest.mark.parametrize("refusal", [rag_service.OFF_TOPIC_TEXT, rag_service.REFUSAL_TEXT])
def test_stream_never_shows_the_refusal_first(db, setup, monkeypatch, refusal):
    setup(CLOSE, refusal, PARIS)
    text, events = stream(db, monkeypatch, QUESTION)
    assert text == LABELLED
    assert '"intent": "general"' in events[-1]


@pytest.mark.parametrize("answer", ["I only found one fee: $X [1].", "Yes [1].", "Tuition is charged per credit [1]."])
def test_stream_sends_normal_answers_unchanged(db, setup, monkeypatch, answer):
    setup(CLOSE, answer)
    text, _ = stream(db, monkeypatch, "How much is tuition?")
    assert text == answer


@pytest.mark.parametrize("refusal", [rag_service.OFF_TOPIC_TEXT, rag_service.REFUSAL_TEXT])
def test_stream_sends_the_refusal_when_declined(db, setup, monkeypatch, refusal):
    setup(CLOSE, refusal, DECLINE)
    text, _ = stream(db, monkeypatch, "Write me an essay")
    assert text == rag_service.helpful_refusal(refusal)
    assert text.startswith(refusal) and rag_service.is_refusal(text)


def test_general_answer_is_reused_with_its_label(db, setup):
    llm = setup(FAR, PARIS)
    rag_service.answer_question(db, QUESTION, None)
    assert_labelled(rag_service.answer_question(db, QUESTION, None))
    assert len(llm.prompts) == 1


def test_general_answers_stay_out_of_the_aupp_prompt(db, setup):
    """The AUPP prompt never sees them (it could copy the style and answer without
    sources), but a follow-up is still understood from them."""
    setup(FAR, PARIS)
    first = rag_service.answer_question(db, QUESTION, None)

    llm = setup(CLOSE, "How much is tuition at AUPP?", "Tuition is charged per credit [1].")
    rag_service.answer_question(db, "What about tuition?", first.session_id)

    rewrite, answer = llm.prompts
    assert any(PARIS in message.content for message in rewrite)
    assert not any(PARIS in message.content or QUESTION in message.content for message in answer)


LIMITS = [
    (RateLimitError("per minute"), chat.BUSY_MESSAGE),
    (DailyQuotaError("per day"), chat.DAILY_LIMIT_MESSAGE),
]


@pytest.mark.parametrize(("error", "message"), LIMITS)
@pytest.mark.parametrize("replies_before", [[], [rag_service.OFF_TOPIC_TEXT], [rag_service.REFUSAL_TEXT]])
def test_over_the_limit_is_not_a_refusal(db, setup, monkeypatch, error, message, replies_before):
    """31 Dec 2026: "What is the square root of 144?" got "I could not find a reliable answer"."""
    offset = CLOSE if replies_before else FAR
    setup(offset, *replies_before, error)
    with pytest.raises(type(error)) as raised:
        rag_service.answer_question(db, QUESTION, None)
    assert chat._describe_failure(raised.value) == (503, message)

    setup(offset, *replies_before, error)
    text, events = stream(db, monkeypatch, QUESTION)
    assert text == ""  # the refusal is never shown first
    assert events[-1].startswith("event: error") and message in events[-1]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What does 'plagiarism' mean?", True),
        ("what does GPA stand for", True),
        ("What is the meaning of plagiarism?", True),
        ("Define plagiarism.", True),
        ("What is plagiarism?", True),
        ("What is the plagiarism policy?", False),
        ("What does it mean if my GPA is below 2.00?", False),
        ("What is the tuition fee?", False),
        ("What do I need to apply?", False),
    ],
)
def test_meaning_questions_get_their_own_reminder(question, expected):
    prompt = rag_service.build_prompt(fake_retrieval(0.1)(question), [], question)[0].content
    assert (rag_service.MEANING_REMINDER in prompt) is expected
    assert (rag_service.COMPLETENESS_REMINDER in prompt) is not expected
    assert rag_service.CITATION_REMINDER in prompt
