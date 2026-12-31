"""The server works out which scholarships are open (30 Dec 2026: the live
answer was "No scholarships are currently open", although one has no closing date)."""

from datetime import date

import pytest

from app.schemas import Source
from app.services import rag_service, retriever
from app.services.retriever import RetrievedChunk
from app.services.scholarships import SCHOLARSHIP_PAGES, Group, application_status, is_open_question, open_answer

TODAY = date(2026, 12, 30)


@pytest.mark.parametrize(
    "question",
    [
        "Which scholarships are open now?",
        "What scholarships can I still apply for?",
        "Are there any scholarships open at the moment?",
        "Can I still apply for a scholarship?",
        "scholarships open now",
    ],
)
def test_open_questions(question: str) -> None:
    assert is_open_question(question)


@pytest.mark.parametrize(
    "question",
    [
        "What scholarships does AUPP offer?",
        "Can I still apply for the Techo scholarship?",
        "Which scholarships are open to international students?",
        "How do I apply for a scholarship?",
        "When do scholarships open?",
        "Is the library open now?",
    ],
)
def test_other_questions_are_left_to_the_llm(question: str) -> None:
    assert not is_open_question(question)


@pytest.mark.parametrize(
    ("text", "group", "detail"),
    [
        ("- Open: July 3, 2026\n- Close: September 18, 2026 (5PM)", Group.closed, "closed on September 18, 2026"),
        ("Application Deadline: Dec 18, 2024", Group.closed, "closed on December 18, 2024"),
        ("- Open: TBC\n- Close: December 30, 2026 (5pm)", Group.open, "apply by December 30, 2026"),  # the last day
        ("- Open: January 5, 2027\n- Close: March 1, 2027", Group.later, "opens on January 5, 2027"),
        ("- This scholarship does not have an open or closed date.", Group.undated, ""),
        ("Scholarship for Spring 2025 is now closed.", Group.closed, "the Spring 2025 round is closed"),
        ("- Close: TBC", Group.unclear, ""),
        ("before the deadline on November 1 to December 15 this year", Group.unclear, ""),
    ],
)
def test_status_from_a_page(text: str, group: Group, detail: str) -> None:
    status = application_status(text, TODAY)
    assert (status.group, status.detail) == (group, detail)


def _source(url: str, title: str) -> Source:
    return Source(title=title, url=url)


UYFC = _source(SCHOLARSHIP_PAGES[-1], "UYFC Scholarship")
EXCELLENCE = _source(SCHOLARSHIP_PAGES[0], "Excellence Scholarships")
CLOSED = "- Close: September 11, 2026 (5pm)"
UNDATED = "- This scholarship does not have an open or closed date."


def test_answer_starts_with_what_visitors_can_still_apply_for() -> None:
    answer = open_answer([(UYFC, CLOSED), (EXCELLENCE, UNDATED)], TODAY)
    assert answer.index("- Excellence Scholarships [2]") < answer.index("- UYFC Scholarship: closed on September 11, 2026 [1]")
    assert "Open now" not in answer  # empty groups are left out
    assert not rag_service.is_refusal(answer)


def test_list_prompt_has_each_status_once_and_not_the_single_scholarship_line() -> None:
    chunks = [
        RetrievedChunk("For grades A to C", 0.1, UYFC),
        RetrievedChunk(CLOSED, 0.2, UYFC),
        RetrievedChunk(UNDATED, 0.3, EXCELLENCE),
    ]
    system = rag_service.build_prompt(chunks, [], "What scholarships does AUPP offer?")[0].content
    assert system.count("UYFC Scholarship: closed on September 11, 2026 [2]") == 1
    assert "Excellence Scholarships [3]" in system
    assert "Then always add this sentence" not in system


class FakeCollection:
    rows = [
        ("For grades A to C", UYFC, 0),
        (CLOSED, UYFC, 1),
        (UNDATED, EXCELLENCE, 0),
    ]

    def count(self) -> int:
        return len(self.rows)

    def get(self, where, include):
        return {
            "documents": [text for text, _, _ in self.rows],
            "metadatas": [
                {"source_title": source.title, "source_url": source.url, "chunk_index": index}
                for _, source, index in self.rows
            ],
        }


def test_open_question_needs_no_embedding_and_no_llm(db, monkeypatch) -> None:
    def fail(question):
        raise AssertionError("embedded")

    monkeypatch.setattr(retriever, "get_collection", FakeCollection)
    monkeypatch.setattr(retriever, "embed_question", fail)
    # conftest's stub LLM fails if it is called.
    response = rag_service.answer_question(db, "Which scholarships are open now?", None)
    assert not response.was_refusal
    assert [source.title for source in response.sources] == ["Excellence Scholarships", "UYFC Scholarship"]
    assert "Excellence Scholarships [1]" in response.answer
