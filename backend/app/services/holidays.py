"""Which campus holidays are this week, and which come next: worked out by the server.

Asked "Is there a holiday this week?" on 30 Dec 2026, the LLM said no (1 January
was that Friday), even with the calendar and the week's dates in its prompt.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.schemas import Source

# "- | Water Festival (Campus closed) | November 23-25, 2026 (M-W)" in the academic calendars.
CLOSED = "(Campus closed)"
_LINE = re.compile(r"\|\s*([^|\n]+?)\s*\(Campus closed\)\s*\|\s*([A-Z][a-z]+) (\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?, (\d{4})")
SHOWN_NEXT = 3

# Every word must be in this list, so "Khmer New Year holiday" or "holiday
# homework" still gets the normal search.
_WORDS = set(
    "is are there a an any the when what which do does we i you have has aupp campus school university holiday holidays "
    "public this next week today tomorrow now coming upcoming soon on at in for it will be closed show list tell me "
    "off day days of".split()
)


@dataclass(frozen=True)
class Holiday:
    name: str
    first: date
    last: date
    source_number: int


def is_holiday_question(question: str) -> bool:
    words = set(re.findall(r"[a-z]+", question.lower().replace("'s", " is")))
    return bool(words & {"holiday", "holidays"}) and words <= _WORDS


def find_holidays(chunks: list[tuple[Source, str]]) -> list[Holiday]:
    """In date order, each once (the calendars repeat them)."""
    found: dict[date, Holiday] = {}
    for number, (_, text) in enumerate(chunks, start=1):
        for name, month, first_day, last_day, year in _LINE.findall(text):
            try:
                first = datetime.strptime(f"{month} {first_day} {year}", "%B %d %Y").date()
                last = first.replace(day=int(last_day)) if last_day else first
            except ValueError:
                continue  # a misspelled month in a PDF: leave it out
            found.setdefault(first, Holiday(name, first, last, number))
    return sorted(found.values(), key=lambda holiday: holiday.first)


def holiday_answer(chunks: list[tuple[Source, str]], today: date) -> str | None:
    """None if the calendars have no holiday from today on (the normal search is used)."""
    holidays = find_holidays(chunks)
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    this_week = [holiday for holiday in holidays if holiday.first <= sunday and holiday.last >= monday]
    later = [holiday for holiday in holidays if holiday.first > sunday][:SHOWN_NEXT]
    if not later and not any(holiday.last >= today for holiday in this_week):
        return None
    week = f"this week ({_day(monday)} to {_day(sunday)})"
    lines = [f"Today is {today:%A}, {_day(today)}."]
    if this_week:
        lines.append(f"**AUPP campus holidays {week}:**\n\n" + _bullets(this_week))
    else:
        lines.append(f"The academic calendar lists no campus holiday {week}.")
    if later:
        lines.append("**Next holidays:**\n\n" + _bullets(later))
    lines.append("The government can change public holidays, so check AUPP's announcements.")
    return "\n\n".join(lines)


def _bullets(holidays: list[Holiday]) -> str:
    return "\n".join(
        f"- {holiday.name}: {holiday.first:%A}, {_day(holiday.first)}"
        + (f" to {holiday.last:%A}, {_day(holiday.last)}" if holiday.last != holiday.first else "")
        + f" [{holiday.source_number}]"
        for holiday in holidays
    )


def _day(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"
