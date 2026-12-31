"""Basic questions that the live site answered badly on 30 Dec 2026."""

from datetime import date

import pytest

from app.schemas import Source
from app.services import rag_service, retriever
from app.services.holidays import holiday_answer, is_holiday_question
from app.services.programs import DEGREE_LISTS_REMINDER, asks_about_subject, degree_list_text, degree_lists
from app.services.retriever import APPLYING, ONLY_MASTERS, TOPIC_PAGES, RetrievedChunk

FALL = Source(title="Academic Calendar Fall 2026", url="https://www.aupp.edu.kh/fall")
SPRING = Source(title="Academic Calendar Spring 2027", url="https://www.aupp.edu.kh/spring")
CALENDARS = [
    (FALL, "15 | Water Festival (Campus closed) | November 23-25, 2026 (M-W)\n- | Peace Day (Campus closed) | December 29, 2026 (T)"),
    (SPRING, "- | International New Year Day (Campus closed) | January 1, 2027 (F)\n- | Victory Over Genocide Day (Campus closed) | January 7, 2027 (Th)"),
]


def test_holidays_this_week_cross_the_year() -> None:
    answer = holiday_answer(CALENDARS, date(2026, 12, 30))
    this_week, later = answer.split("**Next holidays:**")
    assert "Peace Day: Tuesday, December 29, 2026 [1]" in this_week
    assert "International New Year Day: Friday, January 1, 2027 [2]" in this_week
    assert "Victory Over Genocide Day" in later and "Water Festival" not in answer


def test_week_without_a_holiday_and_no_dates_left() -> None:
    answer = holiday_answer(CALENDARS, date(2026, 12, 15))
    assert "lists no campus holiday this week" in answer
    assert "Peace Day" in answer
    assert "Monday, November 23, 2026 to Wednesday, November 25, 2026" in holiday_answer(CALENDARS, date(2026, 11, 20))
    assert holiday_answer(CALENDARS, date(2027, 6, 1)) is None


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Is there a holiday this week?", True),
        ("When's the next holiday?", True),
        ("is tomorrow a holiday", True),
        ("When is the Khmer New Year holiday?", False),
        ("Is the library open on holidays?", False),
        ("What is tuition?", False),
    ],
)
def test_holiday_questions(question: str, expected: bool) -> None:
    assert is_holiday_question(question) is expected


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("How do I apply to AUPP?", True),
        ("Can I apply if I got grade C?", True),
        ("How do I apply for a scholarship?", False),
        ("Can I still apply for Techo?", False),
        ("How do I apply for a student loan?", False),
    ],
)
def test_scholarship_pages_are_left_out_only_for_admission(question: str, expected: bool) -> None:
    assert bool(APPLYING.search(question)) is expected


def _topic_pages(question: str) -> list[str]:
    return [url for pattern, url in TOPIC_PAGES if retriever.re.search(pattern, question, retriever.re.IGNORECASE)]


def test_admission_steps_page_is_added() -> None:
    steps = retriever._page_url("Admission Process")
    assert steps in _topic_pages("How do I apply to AUPP?")
    assert steps in _topic_pages("What are the steps to apply?")
    assert steps not in _topic_pages("How do I apply for a master's degree?")
    assert steps not in _topic_pages("How do I apply for a parking permit?")


def test_bachelor_prices_are_only_left_out_for_masters() -> None:
    assert ONLY_MASTERS.search("How much is the MBA?")
    assert not ONLY_MASTERS.search("How much is tuition?")
    assert not ONLY_MASTERS.search("Tuition for bachelor's and master's?")


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Can I study AI at AUPP?", True),
        ("Is there a nursing program?", True),
        ("Do you offer a PhD?", True),
        ("Is there a dormitory?", False),
        ("Do you have an English program?", False),
        ("Are there scholarships for master's programs?", False),
    ],
)
def test_subject_questions(question: str, expected: bool) -> None:
    assert asks_about_subject(question) is expected


def test_subject_questions_get_the_reminder_and_the_complete_lists() -> None:
    lists = [RetrievedChunk(degree_list_text(source), 0.2, source) for source in degree_lists()]
    assert "- Master of Science in Artificial Intelligence (single degree)" in lists[1].text
    assert DEGREE_LISTS_REMINDER in rag_service.build_prompt(lists, [], "Can I study AI?")[0].content
    assert DEGREE_LISTS_REMINDER not in rag_service.build_prompt(lists, [], "How much is tuition?")[0].content
