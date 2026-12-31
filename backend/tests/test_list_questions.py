"""Scholarship questions get every scholarship page and its dates, and the
evaluation can require every item of a list (22 Dec 2026)."""

from datetime import date

import pytest

from app.services import rag_service, retriever
from eval.run_eval import answer_is_right

TECHO = "https://www.aupp.edu.kh/aupp-scholarships/techo-digital-talent-scholarship/"
UYFC = "https://www.aupp.edu.kh/aupp-scholarships/uyfc-scholarship/"


def _result(rows: list[tuple[str, str, str]]) -> dict:
    """Rows of (text, url, section title), closest first, in Chroma's shape."""
    return {
        "documents": [[text for text, _, _ in rows]],
        "metadatas": [
            [{"source_title": "Page", "source_url": url, "section_title": section} for _, url, section in rows]
        ],
        "distances": [[0.1 + index / 100 for index in range(len(rows))]],
    }


class FakeCollection:
    top = [("Techo covers tuition", TECHO, "Techo > Note")]
    pages = [
        ("Techo covers tuition", TECHO, "Techo > Note"),
        ("Techo majors", TECHO, "Techo > Majors"),
        ("UYFC is for grades A to C", UYFC, "UYFC > Criteria"),
        ("Close: September 18, 2026", TECHO, "Techo > Application Period"),
        ("Close: September 11, 2026", UYFC, "UYFC > Application Period"),
    ]

    def count(self) -> int:
        return 10

    def get(self, where, include):
        return {"ids": [str(index) for index in range(len(self.pages))]}

    def query(self, where=None, **kwargs):
        return _result(self.pages if where else self.top)


@pytest.fixture(autouse=True)
def fake_index(monkeypatch):
    monkeypatch.setattr(retriever, "get_collection", FakeCollection)
    monkeypatch.setattr(retriever, "embed_question", lambda question: (0.0,))


def test_scholarship_list_gets_each_page_with_its_dates_and_no_repeats() -> None:
    texts = [chunk.text for chunk in retriever.retrieve("What scholarships does AUPP offer?")]
    assert texts == [
        "Techo covers tuition",
        "Close: September 18, 2026",
        "UYFC is for grades A to C",
        "Close: September 11, 2026",
    ]


def test_question_about_one_scholarship_uses_the_normal_search() -> None:
    texts = [chunk.text for chunk in retriever.retrieve("What is the Techo Digital Talent Scholarship?")]
    assert texts == ["Techo covers tuition"]


def test_landing_page_is_not_used_for_the_list() -> None:
    # Its "available now!" notes stay up after a scholarship has closed.
    assert "https://www.aupp.edu.kh/aupp-scholarships/" not in retriever.SCHOLARSHIP_PAGES
    assert {TECHO, UYFC} <= set(retriever.SCHOLARSHIP_PAGES)


def test_prompt_covers_closed_dates_and_wrong_assumptions() -> None:
    assert "compare the date in the context with today's date" in rag_service.SYSTEM_PROMPT
    assert "wrong assumption" in rag_service.SYSTEM_PROMPT
    line = rag_service.date_line(date(2026, 12, 22))
    assert "never write about a future date in the past tense" in line
    assert "Every date in 2027 or later is in the future" in line


@pytest.mark.parametrize(
    ("answer", "right"),
    [
        ("Techo and UYFC", True),
        ("Only Techo", False),  # a list with an item missing
        ("Techo and UYFC, which was April 30", False),  # forbidden wording
    ],
)
def test_eval_checks_required_and_forbidden_words(answer: str, right: bool) -> None:
    item = {
        "expected_keywords": ["Techo"],
        "required_keywords": ["Techo", "UYFC"],
        "forbidden_keywords": ["was April"],
    }
    assert answer_is_right(answer, item) is right
