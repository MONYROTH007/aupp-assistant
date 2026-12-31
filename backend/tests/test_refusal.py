"""The threshold refusal: if nothing retrieved is close enough to the question,
the bot refuses, unless the question gets a labelled general answer (test_general.py)."""

from datetime import date

import pytest

from app.config import get_settings
from app.schemas import Source
from app.services import rag_service
from app.services.retriever import SCHOLARSHIP_PAGES, RetrievedChunk

TUITION_SOURCE = Source(title="Tuition and Fees", url="https://www.aupp.edu.kh/tuition", section_title="Fees")


def fake_retrieval(distance: float):
    return lambda question: [
        RetrievedChunk(text="Tuition and Fees\n\nTuition is $X per credit.", distance=distance, source=TUITION_SOURCE)
    ]


class FakeLLM:
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.calls = 0

    def generate(self, prompt) -> str:
        self.calls += 1
        return self.answer


@pytest.fixture
def threshold() -> float:
    return get_settings().retrieval_max_distance


def test_far_chunks_are_refused_and_never_reach_the_aupp_prompt(db, monkeypatch, threshold) -> None:
    llm = FakeLLM("DECLINE")
    monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(threshold + 0.1))
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)

    response = rag_service.answer_question(db, "What is the capital of France?", None)

    assert response.was_refusal
    # The fixed refusal, then where to get help (agreed 16 Dec 2026), and still a refusal.
    assert response.answer == rag_service.HELPFUL_REFUSAL_TEXT
    assert response.answer.startswith(rag_service.REFUSAL_TEXT)
    assert rag_service.is_refusal(response.answer)
    assert response.sources == []
    assert llm.calls == 1  # only to ask whether it is a simple general question


def test_close_chunks_are_answered_with_sources(db, monkeypatch, threshold) -> None:
    llm = FakeLLM("Based on the available AUPP information, tuition is charged per credit [1].")
    monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(threshold - 0.1))
    monkeypatch.setattr(rag_service, "get_llm", lambda: llm)

    response = rag_service.answer_question(db, "How much is tuition?", None)

    assert not response.was_refusal
    assert response.sources == [TUITION_SOURCE]
    assert llm.calls == 1


def test_off_topic_reply_with_a_citation_gets_no_sources(db, monkeypatch, threshold) -> None:
    # Found by the evaluation: "I can only answer AUPP questions [4]" was shown with sources.
    monkeypatch.setattr(rag_service, "retrieve", fake_retrieval(threshold - 0.1))
    monkeypatch.setattr(rag_service, "get_llm", lambda: FakeLLM(f"{rag_service.OFF_TOPIC_TEXT} [1]"))
    monkeypatch.setattr(rag_service, "general_answer", lambda llm, question: None)

    response = rag_service.answer_question(db, "What will the weather be tomorrow?", None)

    assert response.was_refusal
    assert response.sources == []


def test_no_chunks_at_all_is_refused(db, monkeypatch) -> None:
    monkeypatch.setattr(rag_service, "retrieve", lambda question: [])
    monkeypatch.setattr(rag_service, "get_llm", lambda: FakeLLM("DECLINE"))
    assert rag_service.answer_question(db, "Anything?", None).was_refusal


@pytest.mark.parametrize(
    ("answer", "refused"),
    [
        (rag_service.REFUSAL_TEXT, True),
        (f'"{rag_service.REFUSAL_TEXT}"', True),
        ("Tuition is charged per credit, but I have no citation.", True),  # no [n]: not grounded
        ("Tuition is charged per credit [1].", False),
        # A partial answer that mentions the refusal later still keeps its sources.
        (f"Undergraduate tuition is listed [1]. {rag_service.REFUSAL_TEXT}", False),
        # The fixed off-topic reply (rule 4) is a refusal, even with a stray citation.
        (rag_service.OFF_TOPIC_TEXT, True),
        (f"{rag_service.OFF_TOPIC_TEXT} [4]", True),
    ],
)
def test_is_refusal(answer: str, refused: bool) -> None:
    assert rag_service.is_refusal(answer) is refused


def _scholarship_chunk(text: str, url: str = SCHOLARSHIP_PAGES[0]) -> RetrievedChunk:
    return RetrievedChunk(text=text, distance=0.1, source=Source(title="X Scholarship", url=url))


@pytest.mark.parametrize("dates", ["- Close: September 18, 2026 (5PM)", "Application Deadline: Sep 18, 2026"])
def test_closed_scholarship_is_worked_out_by_the_server(dates):
    chunks = [_scholarship_chunk("Covers tuition."), _scholarship_chunk(dates)]
    line = rag_service.closed_scholarship_line(chunks, date(2026, 9, 19))
    assert "Applications for the X Scholarship closed on September 18, 2026 [2]." in line
    assert rag_service.closed_scholarship_line(chunks, date(2026, 9, 18)) == ""  # the last day is still open


def test_no_closed_line_without_a_date_or_for_other_pages():
    today = date(2026, 12, 24)
    assert rag_service.closed_scholarship_line([], today) == ""
    assert rag_service.closed_scholarship_line([_scholarship_chunk("- Close: TBC")], today) == ""
    other = _scholarship_chunk("- Close: September 18, 2026", "https://www.aupp.edu.kh/")
    assert rag_service.closed_scholarship_line([other], today) == ""


def test_completeness_reminder_only_without_an_extra_instruction():
    chunk = _scholarship_chunk("Covers tuition.")
    assert rag_service.COMPLETENESS_REMINDER in rag_service.build_prompt([chunk], [], "Q?")[0].content
    assert rag_service.COMPLETENESS_REMINDER not in rag_service.build_prompt([chunk], [], "Q?", "Be brief.")[0].content


def test_citation_reminder_comes_after_the_context():
    # Rule 1 alone, above a long context, was often ignored in one-sentence answers.
    chunk = RetrievedChunk(
        text="The library opens at 8.", distance=0.1, source=Source(title="Library", url="https://www.aupp.edu.kh/")
    )
    system = rag_service.build_prompt([chunk], [], "When does the library open?")[0].content
    assert system.index("The library opens at 8.") < system.index(rag_service.CITATION_REMINDER)
