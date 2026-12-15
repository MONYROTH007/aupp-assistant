"""Turn a PDF into clean text sections with pdfplumber.

Steps for each page:
1. Read real tables as "cell | cell" rows. Layout boxes that pdfplumber also
   reports as tables, but that hold ordinary paragraphs, are read as text.
2. Read the other text as paragraph boxes (pdfminer's layout analysis, which
   pdfplumber runs for us), skipping rotated text such as decorative side labels.
3. Put the boxes in reading order: on two-column pages, the left column first.
4. A line printed noticeably bigger than the body text is a heading, and
   starts a new section. So does a table row that only names a semester
   ("SPRING 2027 | - | -" in the academic calendars), so that every chunk of
   a calendar says which semester its dates belong to.
Then remove running headers/footers and page numbers, and re-join sentences
that were broken across lines.
"""

import io
import re
from collections import Counter
from dataclasses import dataclass

import pdfplumber
from pdfminer.layout import LTChar, LTComponent, LTFigure, LTTextBox, LTTextLine
from pdfplumber.page import Page

from app.services import cleaner
from app.services.chunker import Section

# A line whose font is at least this much bigger than body text is a heading.
HEADING_SIZE_RATIO = 1.2
MAX_HEADING_LENGTH = 120

# The first cell of a calendar row like "FALL 2027 Semester | - | -".
SEMESTER_HEADING = re.compile(r"(fall|spring|summer)\s+(\d{4})(\s+semester)?", re.IGNORECASE)

# all_texts: also analyse text inside embedded figures (most of the handbook).
# char_margin: a larger value keeps justified text with wide gaps in one line.
LAYOUT_PARAMS = {"all_texts": True, "char_margin": 4.0}


class PdfError(Exception):
    """The PDF could not be read. The message is shown to the admin."""


@dataclass
class _Line:
    text: str
    size: float
    is_table_row: bool = False


@dataclass
class _Block:
    """A paragraph box or a table, with its position on the page."""

    x0: float
    x1: float
    top: float
    lines: list[_Line]


def extract_pdf_sections(pdf_bytes: bytes, document_title: str) -> list[Section]:
    try:
        pdf = pdfplumber.open(io.BytesIO(pdf_bytes), laparams=LAYOUT_PARAMS)
    except Exception as exc:  # pdfplumber raises several different types
        raise PdfError(f"Could not open the PDF: {type(exc).__name__}") from exc
    pages = []
    with pdf:
        for page in pdf.pages:
            pages.append(_read_page(page))
            # Free the page's parsed layout now. pdfplumber otherwise keeps every
            # page until the end: an 11 MB handbook then needed over 200 MB extra,
            # which crashed Render's 512 MB server.
            page.close()

    if not any(pages):
        raise PdfError("The PDF has no extractable text (it may be a scanned image)")

    body_size = _most_common_font_size(pages)
    repeated = cleaner.find_repeated_lines([[line.text for line in page] for page in pages])

    sections: list[Section] = []
    heading = document_title
    for page_number, lines in enumerate(pages, start=1):
        lines = [line for line in lines if _is_content(line, repeated)]
        body: list[str] = []
        previous_was_heading = False
        for line in lines:
            if semester := _semester_heading(line):
                # The calendar's title row comes before the first semester row.
                # Keep it with the first semester instead of in a chunk of its own.
                if heading != document_title:
                    _add_section(sections, heading, body, page_number)
                    body = []
                heading = f"{document_title} > {semester}"
                previous_was_heading = False
            elif _is_heading(line, body_size):
                if not previous_was_heading:
                    _add_section(sections, heading, body, page_number)
                    body = []
                    heading = line.text
                else:
                    # A heading printed over two lines, e.g. "President's" / "Message".
                    heading = f"{heading} {line.text}"
                previous_was_heading = True
            else:
                body.append(line.text)
                previous_was_heading = False
        _add_section(sections, heading, body, page_number)
    return sections


def _read_page(page: Page) -> list[_Line]:
    tables = []
    upright_page = page.filter(lambda obj: obj.get("object_type") != "char" or obj.get("upright", True))
    for table in upright_page.find_tables():
        rows = table.extract()
        if _is_data_table(rows):
            tables.append((table.bbox, rows))

    blocks: list[_Block] = []
    for box in _text_boxes(page.layout):
        # pdfminer measures y from the bottom of the page; pdfplumber from the top.
        top, bottom = page.height - box.y1, page.height - box.y0
        if any(_inside(box.x0, box.x1, top, bottom, bbox) for bbox, _ in tables):
            continue  # this text is read as part of a table below
        lines = [line for text_line in box if isinstance(text_line, LTTextLine) if (line := _read_line(text_line))]
        if lines:
            blocks.append(_Block(box.x0, box.x1, top, lines))

    for bbox, rows in tables:
        rows_as_lines = [_Line(text, 0.0, is_table_row=True) for text in cleaner.table_to_lines(rows)]
        blocks.append(_Block(bbox[0], bbox[2], bbox[1], rows_as_lines))

    return [line for block in _reading_order(blocks, page.width) for line in block.lines]


def _text_boxes(container: LTComponent):
    """All text boxes on the page, including those nested inside figures."""
    for item in container:
        if isinstance(item, LTTextBox):
            yield item
        elif isinstance(item, LTFigure):
            yield from _text_boxes(item)


def _read_line(text_line: LTTextLine) -> _Line | None:
    """The line's text and average font size, without rotated characters."""
    chars = [char for char in text_line if isinstance(char, LTChar) and char.upright]
    text = cleaner.clean_line("".join(char.get_text() for char in text_line
                                      if not isinstance(char, LTChar) or char.upright))
    if not text or not chars:
        return None
    return _Line(text, sum(char.size for char in chars) / len(chars))


def _reading_order(blocks: list[_Block], page_width: float) -> list[_Block]:
    """Order blocks top to bottom, reading the left column before the right one.

    A full-width block (a centred title or a wide paragraph) ends the two
    columns above it.
    """
    ordered: list[_Block] = []
    columns: dict[str, list[_Block]] = {"left": [], "right": []}

    def flush_columns() -> None:
        ordered.extend(columns["left"] + columns["right"])
        columns["left"].clear()
        columns["right"].clear()

    for block in sorted(blocks, key=lambda b: b.top):
        column = _column(block, page_width)
        if column == "full":
            flush_columns()
            ordered.append(block)
        else:
            columns[column].append(block)
    flush_columns()
    return ordered


def _column(block: _Block, page_width: float) -> str:
    middle = page_width / 2
    centre = (block.x0 + block.x1) / 2
    is_wide = block.x1 - block.x0 > page_width * 0.6
    is_centred = abs(centre - middle) < page_width * 0.05
    if is_wide or is_centred:
        return "full"
    return "left" if centre < middle else "right"


def _is_data_table(rows: list[list[str | None]]) -> bool:
    """A real table has 2+ columns, and at least half its rows (and at least 2)
    have 2+ filled cells. Layout boxes fail this test and are read as text."""
    if not rows or max(len(row) for row in rows) < 2:
        return False
    filled_rows = sum(1 for row in rows if sum(1 for cell in row if cell and cell.strip()) >= 2)
    return filled_rows >= 2 and filled_rows * 2 >= len(rows)


def _inside(x0: float, x1: float, top: float, bottom: float, bbox: tuple[float, ...]) -> bool:
    """True if the centre of the box (x0, x1, top, bottom) lies inside bbox."""
    middle_x, middle_y = (x0 + x1) / 2, (top + bottom) / 2
    return bbox[0] <= middle_x <= bbox[2] and bbox[1] <= middle_y <= bbox[3]


def _most_common_font_size(pages: list[list[_Line]]) -> float:
    """The body text size: the font size used for the most characters."""
    sizes: Counter[int] = Counter()
    for page in pages:
        for line in page:
            if not line.is_table_row:
                sizes[round(line.size)] += len(line.text)
    return float(sizes.most_common(1)[0][0]) if sizes else 0.0


def _is_content(line: _Line, repeated: set[str]) -> bool:
    return (
        line.text not in repeated
        and not cleaner.is_page_number(line.text)
        and not cleaner.is_calendar_grid(line.text)
        and cleaner.has_words(line.text)
    )


def _is_heading(line: _Line, body_size: float) -> bool:
    return (
        not line.is_table_row
        and body_size > 0
        and line.size >= body_size * HEADING_SIZE_RATIO
        and len(line.text) <= MAX_HEADING_LENGTH
    )


def _semester_heading(line: _Line) -> str | None:
    """ "Spring 2027 Semester" if the line is a table row that only names a
    semester (every other cell empty), else None."""
    if not line.is_table_row:
        return None
    first, *rest = line.text.split(" | ")
    match = SEMESTER_HEADING.fullmatch(first.strip())
    if not match or any(cell.strip() != "-" for cell in rest):
        return None
    return f"{match.group(1).title()} {match.group(2)} Semester"


def _add_section(sections: list[Section], heading: str, body: list[str], page_number: int) -> None:
    text = "\n".join(cleaner.join_broken_lines(body))
    if text:
        sections.append(Section(title=heading[:500], text=text, page_number=page_number))
