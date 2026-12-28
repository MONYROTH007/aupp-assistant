"""Today's date in Cambodia, and which AUPP semester that falls in.

Questions like "When does the next semester start?" contain no semester name,
so the search can't tell which calendar is meant. The retriever adds the names
worked out here to the search text.
"""

from datetime import date, datetime, timedelta, timezone

# Cambodia is UTC+7 all year (no daylight saving), so a fixed offset is enough.
CAMBODIA_TIME = timezone(timedelta(hours=7))

# Roughly when each AUPP semester runs, from the academic calendars:
# Spring January to mid-May, Summer mid-May to July, Fall August to December.
# Update these if AUPP changes its terms.
SUMMER_STARTS = (5, 16)  # 16 May
FALL_STARTS = (8, 1)  # 1 August


def now_in_cambodia() -> datetime:
    return datetime.now(CAMBODIA_TIME)


def today_in_cambodia() -> date:
    return now_in_cambodia().date()


def current_and_next_semester(today: date) -> tuple[str, str]:
    """E.g. ("Fall 2026", "Spring 2027") for 11 December 2026."""
    month_day = (today.month, today.day)
    year = today.year
    if month_day >= FALL_STARTS:
        return f"Fall {year}", f"Spring {year + 1}"
    if month_day >= SUMMER_STARTS:
        return f"Summer {year}", f"Fall {year}"
    return f"Spring {year}", f"Summer {year}"
