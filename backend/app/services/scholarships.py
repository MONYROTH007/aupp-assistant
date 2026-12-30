"""Which scholarships are open: worked out by the server, not by the LLM.

Live on 30 Dec 2026, "Which scholarships are open now?" was answered "No
scholarships are currently open", although one has no closing date. The dates
are on separate pages, and the LLM was unreliable at comparing them all.

    is_open_question:   "Which scholarships can I still apply for?"
    application_status: open / not open yet / no closing date / closed, from a page's text.
    open_answer:        the ready-made answer to such a question (no LLM call).
    status_lines:       the same facts for the prompt, for other list questions.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

from app.schemas import Source
from app.seed_sources import SEED_SOURCES

# One page per scholarship. The landing page is left out: its "available now!"
# notes stay up after a scholarship has closed (UYFC, seen 22 Dec 2026).
SCHOLARSHIP_PAGES = [
    source.url
    for source in SEED_SOURCES
    if "/aupp-scholarships/" in source.url and not source.url.endswith("/aupp-scholarships/")
]
CONTACT_URL = next(source.url for source in SEED_SOURCES if source.title == "Contact Us")

_DATE = r"\s*([A-Z][a-z]{2})[a-z]*\.? (\d{1,2}), (\d{4})"
# "Close: September 18, 2026 (5PM)" or "Application Deadline: Dec 18, 2024".
CLOSING_DATE = re.compile(rf"(?:Close|Application Deadline):{_DATE}")
OPENING_DATE = re.compile(rf"Open:{_DATE}")
NO_CLOSING_DATE = re.compile(r"does not have an open or closed? date", re.IGNORECASE)
# "Scholarship for Spring 2025 is now closed."
ROUND_CLOSED = re.compile(r"\bfor ((?:Spring|Summer|Fall) \d{4}) is now closed", re.IGNORECASE)

# Every word of the question must be in one of these sets, so a question with a
# condition ("... open to international students?") still goes to the LLM.
_OPEN_WORDS = set("open apply applying accepting now currently still today".split())
_OTHER_WORDS = set(
    "scholarship scholarships what which any all list show me the a an is are there do does can could i we you "
    "for to at in of right moment this that applications application aupp have has offer available please".split()
)


class Group(Enum):
    """In the order they are shown. The value is the heading."""

    open = "Open now"
    undated = "No closing date listed (you may be able to apply now: check with AUPP)"
    later = "Not open yet"
    unclear = "Dates not clear on AUPP's website (check with AUPP)"
    closed = "Closed"


@dataclass
class Status:
    group: Group
    detail: str = ""  # "closed on September 18, 2026"


def is_open_question(question: str) -> bool:
    words = set(re.findall(r"[a-z]+", question.lower()))
    return (
        bool(words & {"scholarship", "scholarships"})
        and bool(words & _OPEN_WORDS)
        and words <= _OPEN_WORDS | _OTHER_WORDS
    )


def has_status(text: str) -> bool:
    """True for the part of a page that says when applications open or close."""
    return any(pattern.search(text) for pattern in (CLOSING_DATE, OPENING_DATE, NO_CLOSING_DATE, ROUND_CLOSED))


def application_status(text: str, today: date) -> Status:
    opening, closing = _find_date(OPENING_DATE, text), _find_date(CLOSING_DATE, text)
    if closing and closing < today:
        return Status(Group.closed, f"closed on {_written(closing)}")
    if opening and opening > today:
        return Status(Group.later, f"opens on {_written(opening)}")
    if closing:  # the last day is still open
        return Status(Group.open, f"apply by {_written(closing)}")
    if NO_CLOSING_DATE.search(text):
        return Status(Group.undated)
    if found := ROUND_CLOSED.search(text):
        return Status(Group.closed, f"the {found[1]} round is closed")
    return Status(Group.unclear)


def status_lines(numbered: list[tuple[int, Source, str]], today: date) -> str:
    """The scholarships grouped by status, each with its [n].

    numbered: (n, source, text) for each chunk, in the order of the prompt."""
    pages: dict[str, tuple[int, Source, str]] = {}
    for number, source, text in numbered:
        # The chunk with the dates, or the page's first chunk if none has any.
        if source.url in SCHOLARSHIP_PAGES and (source.url not in pages or _is_better(text, pages[source.url][2])):
            pages[source.url] = (number, source, text)
    groups: dict[Group, list[str]] = {group: [] for group in Group}
    for number, source, text in pages.values():
        status = application_status(text, today)
        detail = f": {status.detail}" if status.detail else ""
        groups[status.group].append(f"- {source.title}{detail} [{number}]")
    return "\n\n".join(f"**{group.value}**\n\n" + "\n".join(lines) for group, lines in groups.items() if lines)


def open_answer(chunks: list[tuple[Source, str]], today: date) -> str:
    numbered = [(number, source, text) for number, (source, text) in enumerate(chunks, start=1)]
    return (
        f"Here is the status of AUPP's scholarships today ({_written(today)}):\n\n"
        f"{status_lines(numbered, today)}\n\n"
        "Ask me about any of these to see who can apply and how. "
        f"To confirm dates or the next round, [contact AUPP]({CONTACT_URL})."
    )


def _is_better(text: str, current: str) -> bool:
    return has_status(text) and not has_status(current)


def _find_date(pattern: re.Pattern, text: str) -> date | None:
    found = pattern.search(text)
    return datetime.strptime(" ".join(found.groups()), "%b %d %Y").date() if found else None


def _written(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"
