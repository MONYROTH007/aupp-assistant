"""Follow-up rewriting: a dependent follow-up is rewritten (one LLM call) into
a standalone question for the SEARCH only; the chat, the database and the
answer prompt keep the visitor's wording."""

import pytest
from sqlalchemy import select

from app.models import ChatMessage, MessageRole
from app.schemas import Source
from app.services import followup, rag_service
from app.services.retriever import RetrievedChunk


@pytest.mark.parametrize(
    "question",
    [
        "What about master's?",
        "When is it due?",
        "How do I apply there?",
        "Are those programs accredited in Cambodia and abroad?",
        "And for international students?",
        "How much?",  # short
    ],
)
def test_dependent_questions(question):
    assert followup.looks_dependent(question)


@pytest.mark.parametrize(
    "question",
    [
        "How much is tuition for the MBA program per year?",
        "What scholarships does AUPP offer for international students?",
        "Does AUPP have a bachelor's degree in cybersecurity?",
    ],
)
def test_standalone_questions(question):
    assert not followup.looks_dependent(question)


class ScriptedLLM:
    """Answers generate() calls in order; remembers each prompt."""

    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class RecordingRetrieval:
    def __init__(self) -> None:
        self.searches: list[str] = []

    def __call__(self, text: str) -> list[RetrievedChunk]:
        self.searches.append(text)
        return [RetrievedChunk(text="Tuition text", distance=0.1, source=Source(title="Tuition", url="https://x/t"))]


@pytest.fixture
def retrieval(monkeypatch):
    recorder = RecordingRetrieval()
    monkeypatch.setattr(rag_service, "retrieve", recorder)
    return recorder


def use_llm(monkeypatch, llm):
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)


def test_follow_up_is_searched_and_answered_as_rewritten_but_saved_as_asked(db, monkeypatch, retrieval):
    llm = ScriptedLLM(
        "Tuition is $3,000 per semester [1].",  # answer to the first question
        '"How much is tuition for master\'s programs at AUPP?"',  # the rewrite (quotes removed)
        "Master's tuition is per course [1].",  # answer to the follow-up
    )
    use_llm(monkeypatch, llm)
    first = rag_service.answer_question(db, "How much is tuition per year?", None)

    rag_service.answer_question(db, "What about master's?", first.session_id)

    assert retrieval.searches == ["How much is tuition per year?", "How much is tuition for master's programs at AUPP?"]
    # The rewrite prompt saw the conversation; the answer prompt ends with the rewrite.
    rewrite_prompt, answer_prompt = llm.prompts[1], llm.prompts[2]
    # (Any position: inside one test transaction every row has the same now(), so
    # the order of earlier messages isn't fixed; in real use each is its own transaction.)
    assert any(message.content == "How much is tuition per year?" for message in rewrite_prompt[1:-1])
    assert rewrite_prompt[-1].content.endswith("What about master's?")
    assert answer_prompt[-1].content == "How much is tuition for master's programs at AUPP?"
    # Saved (so analytics count) as the visitor asked it.
    questions = db.scalars(
        select(ChatMessage.content)
        .where(ChatMessage.session_id == first.session_id, ChatMessage.role == MessageRole.user)
        .order_by(ChatMessage.created_at)
    ).all()
    assert questions == ["How much is tuition per year?", "What about master's?"]


def test_first_question_is_never_rewritten(db, monkeypatch, retrieval):
    llm = ScriptedLLM("Answer [1].")
    use_llm(monkeypatch, llm)
    rag_service.answer_question(db, "How much?", None)  # short, but no conversation yet
    assert retrieval.searches == ["How much?"]
    assert len(llm.prompts) == 1


def test_after_small_talk_only_there_is_nothing_to_rewrite(db, monkeypatch, retrieval):
    llm = ScriptedLLM("Answer [1].")
    use_llm(monkeypatch, llm)
    hello = rag_service.answer_question(db, "Hi!", None)
    rag_service.answer_question(db, "Tuition?", hello.session_id)
    assert retrieval.searches == ["Tuition?"]
    assert len(llm.prompts) == 1


def test_standalone_follow_up_is_not_rewritten(db, monkeypatch, retrieval):
    llm = ScriptedLLM("Answer one [1].", "Answer two [1].")
    use_llm(monkeypatch, llm)
    first = rag_service.answer_question(db, "How much is tuition per year?", None)
    rag_service.answer_question(db, "What scholarships does AUPP offer for international students?", first.session_id)
    assert retrieval.searches[1] == "What scholarships does AUPP offer for international students?"
    assert len(llm.prompts) == 2  # no rewrite call


@pytest.mark.parametrize("failure", [RuntimeError("busy"), "", "x" * 400])
def test_failed_or_odd_rewrite_falls_back_to_the_original(db, monkeypatch, retrieval, failure):
    llm = ScriptedLLM("Answer one [1].", failure, "Answer two [1].")
    use_llm(monkeypatch, llm)
    first = rag_service.answer_question(db, "How much is tuition per year?", None)

    response = rag_service.answer_question(db, "What about master's?", first.session_id)

    assert retrieval.searches[1] == "What about master's?"
    assert response.answer == "Answer two [1]."  # the chat still works


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("How much is MBA tuition?", "How much is MBA tuition?"),
        ('"How much is MBA tuition?"', "How much is MBA tuition?"),
        ("Rewritten question: How much is MBA tuition?", "How much is MBA tuition?"),
        ("How much is MBA tuition?\nThis asks about fees.", "How much is MBA tuition?"),
        ("", ""),
    ],
)
def test_clean(raw, clean):
    assert followup._clean(raw) == clean
