"""The conversation history in the prompt, and the header of uploaded PDFs.

- A question that got no answer (the LLM failed) is left out of the history,
  so "Try again" doesn't put the same question in twice, and a retried first
  question still counts as the first (answer cache, no rewrite call).
- Earlier answers go into the prompt without their [n] marks, which pointed
  at another turn's context.
- An uploaded PDF whose name isn't plain ASCII can still be opened.
"""

import pytest
from fastapi.responses import Response
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import select

from app.models import ChatMessage, ChatSession, MessageRole
from app.routers.documents import content_disposition
from app.schemas import Source
from app.services import answer_cache, rag_service
from app.services.retriever import RetrievedChunk


class ScriptedLLM:
    """Answers generate() calls in order (an Exception is raised); remembers each prompt."""

    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture(autouse=True)
def one_chunk(monkeypatch) -> None:
    chunk = RetrievedChunk(text="Tuition text", distance=0.1, source=Source(title="Tuition", url="https://x/t"))
    monkeypatch.setattr(rag_service, "retrieve", lambda text: [chunk])


def use_llm(monkeypatch, llm) -> None:
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)


def contents(prompt) -> list[str]:
    """The conversation part of a prompt (everything after the system message)."""
    return [message.content for message in prompt[1:]]


# ---------- Unanswered questions ----------


def test_retry_after_a_failed_first_question(db, monkeypatch):
    llm = ScriptedLLM(RuntimeError("busy"), "Tuition is $3,000 [1].")
    use_llm(monkeypatch, llm)
    with pytest.raises(RuntimeError):
        rag_service.answer_question(db, "How much is tuition?", None)
    # The failed question's session is the one "Try again" continues (the
    # stream sends its id before the answer starts).
    session_id = db.scalar(select(ChatSession.id).order_by(ChatSession.created_at.desc()))

    response = rag_service.answer_question(db, "How much is tuition?", session_id)

    assert response.answer == "Tuition is $3,000 [1]."
    # The question is in the prompt once, and no rewrite call was made.
    assert contents(llm.prompts[1]) == ["How much is tuition?"]
    assert len(llm.prompts) == 2
    # Still the first question, so its answer is cached for the next visitor.
    assert answer_cache.get("How much is tuition?") is not None


def test_unanswered_question_in_the_middle_is_left_out(db, monkeypatch):
    llm = ScriptedLLM(
        "Tuition is $3,000 [1].",
        RuntimeError("busy"),
        "Scholarships cover up to 50% [1].",
    )
    use_llm(monkeypatch, llm)
    first = rag_service.answer_question(db, "How much is tuition per year?", None)
    with pytest.raises(RuntimeError):
        rag_service.answer_question(db, "Where is the campus located in Phnom Penh?", first.session_id)

    rag_service.answer_question(db, "What scholarships does AUPP offer for international students?", first.session_id)

    assert contents(llm.prompts[2]) == [
        "How much is tuition per year?",
        "Tuition is $3,000.",  # citation removed, see below
        "What scholarships does AUPP offer for international students?",
    ]


# ---------- Fixed replies ----------


def test_small_talk_and_about_replies_are_left_out_of_the_history(db, monkeypatch):
    llm = ScriptedLLM("Tuition is $3,000 [1].", "Scholarships cover up to 50% [1].")
    use_llm(monkeypatch, llm)
    hello = rag_service.answer_question(db, "Hi!", None)
    rag_service.answer_question(db, "Who are you?", hello.session_id)
    rag_service.answer_question(db, "How much is tuition per year?", hello.session_id)
    rag_service.answer_question(db, "Thanks!", hello.session_id)

    rag_service.answer_question(db, "What scholarships does AUPP offer for international students?", hello.session_id)

    # Only the real question and its answer come before the new question.
    assert contents(llm.prompts[1]) == [
        "How much is tuition per year?",
        "Tuition is $3,000.",
        "What scholarships does AUPP offer for international students?",
    ]


def test_small_talk_does_not_push_real_questions_out(db, monkeypatch):
    llm = ScriptedLLM("Tuition is $3,000 [1].", "Scholarships cover up to 50% [1].")
    use_llm(monkeypatch, llm)
    first = rag_service.answer_question(db, "How much is tuition per year?", None)
    # Six fixed-reply messages: once, these alone filled the six-message history.
    for message in ["Thanks!", "Who are you?", "Thank you so much!"]:
        rag_service.answer_question(db, message, first.session_id)

    rag_service.answer_question(db, "What scholarships does AUPP offer for international students?", first.session_id)

    assert contents(llm.prompts[1])[:2] == ["How much is tuition per year?", "Tuition is $3,000."]


def test_refusals_stay_in_the_history(db, monkeypatch):
    llm = ScriptedLLM(rag_service.REFUSAL_TEXT, "DECLINE", "Scholarships cover up to 50% [1].")
    use_llm(monkeypatch, llm)
    first = rag_service.answer_question(db, "Is there a dress code for exams?", None)

    rag_service.answer_question(db, "What scholarships does AUPP offer for international students?", first.session_id)

    # A follow-up may refer to the refused question, so it stays.
    assert contents(llm.prompts[2])[:2] == ["Is there a dress code for exams?", rag_service.HELPFUL_REFUSAL_TEXT]


# ---------- Citations in the history ----------


@pytest.mark.parametrize(
    ("answer", "clean"),
    [
        ("Tuition is $3,000 [1].", "Tuition is $3,000."),
        ("Fees [1, 3] and dates [2].", "Fees and dates."),
        ("- MBA [4]\n- MSc [5]", "- MBA\n- MSc"),
        ("No citations here.", "No citations here."),
    ],
)
def test_without_citations(answer, clean):
    assert rag_service.without_citations(answer) == clean


def test_earlier_answers_lose_their_citations_in_the_prompt(db):
    chunk = RetrievedChunk(text="MBA fees", distance=0.1, source=Source(title="MBA", url="https://x/m"))
    history = [
        ChatMessage(role=MessageRole.user, content="How much is tuition?"),
        ChatMessage(role=MessageRole.assistant, content="It is $3,000 [2]."),
    ]
    prompt = rag_service.build_prompt([chunk], history, "What about the MBA?")
    assert isinstance(prompt[1], HumanMessage)
    assert isinstance(prompt[2], AIMessage) and prompt[2].content == "It is $3,000."
    # The current context keeps its numbers.
    assert "[1] Source: MBA" in prompt[0].content


# ---------- Uploaded PDF file names ----------


@pytest.mark.parametrize(
    "filename",
    ["Student Handbook.pdf", "Handbook – 2026.pdf", "“Policies”.pdf", "សៀវភៅណែនាំ.pdf", 'a"b\\c.pdf'],
)
def test_content_disposition_works_for_any_file_name(filename):
    header = content_disposition(filename)
    # Starlette encodes headers as Latin-1: this raised UnicodeEncodeError before.
    Response(content=b"%PDF", media_type="application/pdf", headers={"Content-Disposition": header})
    assert header.isascii()
    assert header.startswith('inline; filename="')


def test_content_disposition_keeps_the_real_name_for_browsers():
    header = content_disposition("Handbook – 2026.pdf")
    assert 'filename="Handbook _ 2026.pdf"' in header
    assert "filename*=UTF-8''Handbook%20%E2%80%93%202026.pdf" in header
