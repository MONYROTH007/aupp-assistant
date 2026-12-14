"""Small text clean-up helpers shared by the web scraper and the PDF processor."""

import re
import unicodedata
from collections import Counter

# "7", "07", "Page 7", "7 / 20", "Page 7 of 20"
_PAGE_NUMBER = re.compile(r"^(page\s*)?\d{1,3}(\s*(/|of)\s*\d{1,3})?$", re.IGNORECASE)
# A row of a printed month grid: "SUN MON TUE ..." or "1 2 3 4 5 6 7".
_CALENDAR_GRID = re.compile(r"^((sun|mon|tue|wed|thu|fri|sat|\d{1,2})\b\s*)+$", re.IGNORECASE)
_SENTENCE_END = (".", "!", "?", ":", ";")
_LIST_MARKERS = ("•", "-", "*", "–", "▪", "●")


def clean_line(text: str) -> str:
    """Normalise one line: unify Unicode forms (e.g. PDF ligatures) and collapse spaces."""
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip()


def is_page_number(line: str) -> bool:
    return bool(_PAGE_NUMBER.match(line.strip()))


def is_calendar_grid(line: str) -> bool:
    return bool(_CALENDAR_GRID.match(line.strip()))


def has_words(line: str) -> bool:
    """True if the line has at least two letters (drops stray digits and symbols)."""
    return sum(ch.isalpha() for ch in line) >= 2


def find_repeated_lines(pages: list[list[str]], min_fraction: float = 0.5) -> set[str]:
    """Lines that appear on at least `min_fraction` of pages: running headers and footers.

    Needs at least 3 pages, otherwise real content could be mistaken for a header.
    """
    if len(pages) < 3:
        return set()
    counts = Counter(line for page in pages for line in set(page))
    threshold = max(2, int(len(pages) * min_fraction))
    return {line for line, count in counts.items() if count >= threshold}


def _is_list_item(line: str) -> bool:
    return line.startswith(_LIST_MARKERS) or bool(re.match(r"^\d{1,2}[.)]\s", line))


def join_broken_lines(lines: list[str]) -> list[str]:
    """Re-join sentences that a PDF broke across lines.

    A line is glued to the previous one when the previous line does not end a
    sentence and the new line starts in lower case (or the previous line ends
    with a comma). Hyphenated word breaks ("infor-" + "mation") are re-joined too.
    Table rows (containing " | ") are never joined.
    """
    joined: list[str] = []
    for line in lines:
        if joined and " | " not in line and " | " not in joined[-1] and not _is_list_item(line):
            previous = joined[-1]
            starts_lower = line[:1].islower()
            if previous.endswith("-") and starts_lower:
                joined[-1] = previous[:-1] + line
                continue
            if not previous.endswith(_SENTENCE_END) and (starts_lower or previous.endswith(",")):
                joined[-1] = f"{previous} {line}"
                continue
        joined.append(line)
    return joined


def table_to_lines(rows: list[list[str | None]]) -> list[str]:
    """Turn table rows into "cell | cell | cell" lines, one line per row.

    Keeping each row on one line means the chunker never splits a row in half.
    """
    lines = []
    for row in rows:
        cells = [clean_line(cell or "") for cell in row]
        if any(cells):
            lines.append(" | ".join(cell or "-" for cell in cells))
    return lines


def drop_skipped_paragraphs(lines: list[str], starts: tuple[str, ...]) -> list[str]:
    """Remove the paragraphs (lines) that begin with one of `starts`: out-of-date
    text on an official page, listed in seed_sources.py."""
    return [line for line in lines if not line.startswith(starts)]


def drop_consecutive_duplicates(lines: list[str]) -> list[str]:
    """Remove a line when it repeats the line just before it."""
    result: list[str] = []
    for line in lines:
        if not result or line != result[-1]:
            result.append(line)
    return result
