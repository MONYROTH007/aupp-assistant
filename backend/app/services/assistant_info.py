"""Replies to questions about the assistant itself (agreed 16 Dec 2026).

"Who are you?", "Is this accurate?", "Where does your information come
from?", "How up to date are you?" (detected in services/intents.py). The
reply is built from real data, without the embedding API or the LLM:

- the number of indexed documents and when they were last indexed (database);
- the latest Gemini evaluation results (EVAL below, from docs/evaluation.md);
- the limitations: English only, may be wrong, check important details with AUPP.
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentStatus, DocumentType
from app.services.dates import CAMBODIA_TIME
from app.services.intents import AboutTopic


@dataclass(frozen=True)
class EvalResults:
    run_on: date
    questions: int
    answerable: int  # questions the AUPP sources can answer; the rest should be refused
    retrieval_hits: int  # answerable questions where search found the right text
    keyword_matches: int  # answerable questions whose answer has the expected facts
    refusals_correct: int  # questions correctly answered or refused, of all questions


# The one place for the evaluation results quoted to visitors. From
# docs/evaluation.md, "Full evaluation with Gemini on Render (15 December 2026)".
# Update this (and its date) after a new run of eval/run_gemini_eval.sh.
EVAL = EvalResults(
    run_on=date(2026, 12, 15),
    questions=41,
    answerable=34,
    retrieval_hits=33,
    keyword_matches=33,
    refusals_correct=41,
)

LIMITATIONS = (
    "**Please keep in mind:**\n"
    "- I answer in English only.\n"
    "- Answers marked \"General answer\" don't come from AUPP: they are the AI's general knowledge.\n"
    "- I can be wrong: I may misread a source, and AUPP pages can change after I last read them.\n"
    "- Always check important details, such as fees, deadlines and requirements, with the official "
    "AUPP website or the relevant AUPP office before you rely on them."
)


@dataclass(frozen=True)
class IndexStats:
    documents: int
    web_pages: int
    pdfs: int
    faq_lists: int
    last_indexed: date | None  # in Cambodian time


def index_stats(db: Session) -> IndexStats:
    """How many documents are indexed (by type) and when the latest was indexed."""
    rows = db.execute(
        select(Document.document_type, func.count(), func.max(Document.last_indexed_at))
        .where(Document.status == DocumentStatus.indexed)
        .group_by(Document.document_type)
    ).all()
    counts = {document_type: count for document_type, count, _ in rows}
    latest = max((last for _, _, last in rows if last is not None), default=None)
    return IndexStats(
        documents=sum(counts.values()),
        web_pages=counts.get(DocumentType.webpage, 0),
        pdfs=counts.get(DocumentType.pdf, 0),
        faq_lists=counts.get(DocumentType.faq, 0),
        last_indexed=latest.astimezone(CAMBODIA_TIME).date() if latest else None,
    )


def about_reply(db: Session, topic: AboutTopic) -> str:
    stats = index_stats(db)
    if topic == "accuracy":
        parts = [_accuracy(), _sources(stats)]
    elif topic == "sources":
        parts = [_sources(stats), "If the answer isn't in these sources, I say so instead of guessing."]
    elif topic == "freshness":
        parts = [_freshness(stats)]
    else:  # "about": who I am and what I can do
        parts = [
            "I'm AUPP Assistant, a chatbot for the American University of Phnom Penh. I answer questions "
            "about admissions, programs, tuition, scholarships, international admissions, the academic "
            "calendar, student policies and general university information.",
            _sources(stats),
        ]
    return "\n\n".join([*parts, LIMITATIONS])


def _sources(stats: IndexStats) -> str:
    if stats.documents == 0:
        return "My answers about AUPP come only from official AUPP web pages and documents, but none are loaded at the moment."
    parts = [_plural(stats.web_pages, "web page")]
    if stats.pdfs:
        parts.append(_plural(stats.pdfs, "PDF document"))
    if stats.faq_lists:
        parts.append(_plural(stats.faq_lists, "Student Portal FAQ list"))
    kinds = ", ".join(parts[:-1]) + f" and {parts[-1]}" if len(parts) > 1 else parts[0]
    text = (
        f"My answers about AUPP come only from {_plural(stats.documents, 'official AUPP document')} ({kinds}), "
        "and each answer lists the sources it used."
    )
    if stats.last_indexed:
        text += f" The most recent update was on {_day(stats.last_indexed)}."
    return text


def _freshness(stats: IndexStats) -> str:
    if stats.last_indexed is None:
        return "I have no AUPP documents loaded at the moment."
    # The date is the latest update to any document, not to every one.
    return (
        f"I use {_plural(stats.documents, 'official AUPP document')}, and my most recent update was on "
        f"{_day(stats.last_indexed)}. If AUPP changes a page after I last read it, my answers won't "
        "include the change until the page is updated here."
    )


def _accuracy() -> str:
    return (
        f"In my last test ({_day(EVAL.run_on)}, {EVAL.questions} test questions):\n"
        f"- the right AUPP text was found for {_score(EVAL.retrieval_hits, EVAL.answerable)} "
        "questions that the AUPP sources can answer;\n"
        f"- the answer contained the expected facts for {_score(EVAL.keyword_matches, EVAL.answerable)};\n"
        f"- {_score(EVAL.refusals_correct, EVAL.questions)} questions were correctly answered or declined.\n\n"
        "That is a small test, not a guarantee."
    )


def _score(part: int, whole: int) -> str:
    return f"{part} of {whole} ({round(100 * part / whole)}%)"


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _day(day: date) -> str:
    return f"{day.day} {day:%B %Y}"
