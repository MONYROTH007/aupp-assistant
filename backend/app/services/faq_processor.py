"""FAQ lists exported from the AUPP Student Portal (SharePoint) as CSV.

AUPP gave permission on 17 Dec 2026 to use the "FAQs" and "Academic Advising
FAQs" lists. Each row is one question and its answer, so each row becomes ONE
chunk, never split:

    text:          "Q: <question>\nA: <answer>"
    section_title: "<document title> > <topic> > <question>" (no topic: left out)

The upload is checked before anything is stored (read_faq is called by the
upload route, and again when the stored file is indexed):
- the columns are found by name, in any order and letter case ("Question",
  "Answer", and optionally "Topics");
- answers are cleaned: HTML tags removed (links keep their public address),
  extra spaces and zero-width characters dropped, and links to files on the
  portal, which visitors can't open, replaced by a note saying so;
- rows with an empty question or answer are skipped and counted;
- a row that names a person (Mr./Ms./Mrs./Dr. + name) or gives a mobile phone
  number REJECTS the whole upload, listing those rows, so staff can edit the
  CSV. Names are never changed automatically: only a person can tell what the
  sentence should say instead. Official contacts AUPP publishes by name can be
  allowed in the FAQ_APPROVED_NAMES setting (agreed 17 Dec 2026); phone numbers
  have no such list.
"""

import csv
import io
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser

from app.config import get_settings
from app.services.chunker import Chunk

NOT_UTF8 = "The CSV could not be read as text. Please save it as CSV UTF-8 and try again."
EMPTY_FILE = "The file is empty."
NO_ROWS = "The CSV has no rows with both a question and an answer."

# The Student Portal lists the FAQs come from. Answers cite them (documents.source_url);
# the admin picks one on upload or pastes another portal address. Keep in step
# with PORTAL_LISTS in the frontend's DocumentsPanel.tsx.
PORTAL_LISTS = {
    "FAQs": "https://aupp.sharepoint.com/sites/Student_Portal/Lists/FAQs/AllItems.aspx",
    "Academic Advising FAQs": "https://aupp.sharepoint.com/sites/Student_Portal/Lists/Academic%20Advising%20FAQs/AllItems.aspx",
}
PORTAL_ADDRESS = "https://aupp.sharepoint.com/"
NOT_A_PORTAL_URL = (
    "The source link must be an address on the AUPP Student Portal, starting with https://aupp.sharepoint.com/."
)

# What a portal-only link becomes: visitors can't open SharePoint files.
PORTAL_GUIDE = "(step-by-step guide on the AUPP Student Portal, AUPP login required)"

# Header names, compared in lower case. SharePoint calls the column "Topics";
# "Topic" is accepted too.
QUESTION_COLUMN = "question"
ANSWER_COLUMN = "answer"
TOPIC_COLUMNS = ("topics", "topic")

# Flagged rows listed in the error message; the rest are counted.
MAX_LISTED_PROBLEMS = 15

# Zero-width spaces and joiners, word joiner, byte-order mark.
ZERO_WIDTH = re.compile("[​‌‍⁠﻿]")

# The words that introduce a link, as written in the real export: "Click Here",
# "Click the link", "Kindly click here to view", "Click the link to follow the
# instructions", "Please click this link for instruction", "Please follow the instructions".
LEAD_IN = (
    r"(?:(?:kindly|please)\s+)?"
    r"(?:click\s+(?:on\s+)?(?:the\s+|this\s+)?(?:link|here)(?:\s+below)?(?:\s+(?:to|for)\b[^\n:–-]*)?"
    r"|follow\s+the\s+instructions)"
)
# A file name: "How to Add course in Rean.pdf", "How do I check my tuition .pdf".
FILE_NAME = r"[^\n]*?\.(?:pdf|docx?|pptx?|xlsx?)\b"
# A lead-in and a file name written as plain text (no link): "Click the link to view - X.pdf".
LINK_PHRASE = re.compile(rf"{LEAD_IN}\s*[-–:]?\s*{FILE_NAME}", re.IGNORECASE)
# A lead-in left in front of the note once its link was replaced: "Click Here - (step-by-step …)".
# Also when the link's own words come between: "Click the link to view the tutorial: Pay Parking Fee (…)".
DANGLING_LEAD_IN = re.compile(rf"{LEAD_IN}\s*[-–:]?\s*(?=[^\n]*?{re.escape(PORTAL_GUIDE)})", re.IGNORECASE)
# A bare address of a file or page on the portal.
PORTAL_URL = re.compile(r"https?://[\w.-]*sharepoint\.com/\S*", re.IGNORECASE)

# A title and a capitalised name: "Mr. Bora", "Ms Sophea", "Dr. Chan".
PERSON_TITLE = re.compile(r"\b(?:Mr|Mrs|Ms|Dr)\.?\s+[A-Z][a-z]+")
# Something that may be a Cambodian phone number: +855 or 0, then digits with
# spaces, dots or dashes. phone_area_code() checks the digit count.
PHONE_CANDIDATE = re.compile(r"(?:\+\s?855|\(\+?855\)|\b855|\b0)[\d\s.-]{7,14}\d")
# Area codes of fixed (office) lines: Phnom Penh is 023. Every other number
# (012, 097, 070, ...) is a mobile, which here means a person's own phone.
OFFICE_AREA_CODES = ("23",)


class FaqError(Exception):
    """A problem with the CSV, written for the admin who uploaded it."""


@dataclass
class FaqEntry:
    question: str
    answer: str
    topic: str


@dataclass
class FaqResult:
    entries: list[FaqEntry]
    # Rows left out because the question or answer was empty.
    skipped: int = 0
    # Problems that stop the upload: (spreadsheet row number, question, reason).
    problems: list[tuple[int, str, str]] = field(default_factory=list)
    # Named people let through by FAQ_APPROVED_NAMES, as written in the answers.
    approved_names: list[str] = field(default_factory=list)


def read_faq(csv_bytes: bytes, approved_names: list[str] | None = None) -> FaqResult:
    """Parse and clean the CSV, then check it. Raises FaqError with a message for
    the admin if the file can't be used (including rows that name a person).
    `approved_names` defaults to the FAQ_APPROVED_NAMES setting."""
    try:
        text = csv_bytes.decode("utf-8-sig")  # SharePoint's export starts with a byte-order mark
    except UnicodeDecodeError:
        raise FaqError(NOT_UTF8)
    if not text.strip():
        raise FaqError(EMPTY_FILE)

    if approved_names is None:
        approved_names = get_settings().faq_approved_name_list
    result = parse_faq(text, approved_names)
    if result.problems:
        raise FaqError(describe_problems(result.problems))
    if not result.entries:
        raise FaqError(NO_ROWS)
    return result


def parse_faq(text: str, approved_names: Sequence[str] = ()) -> FaqResult:
    """Read the rows and clean them; records problems instead of raising."""
    reader = csv.reader(io.StringIO(text))
    header = next(reader, [])
    columns = {name.strip().lower(): index for index, name in enumerate(header)}
    if QUESTION_COLUMN not in columns or ANSWER_COLUMN not in columns:
        found = ", ".join(f'"{name.strip()}"' for name in header if name.strip()) or "none"
        raise FaqError(f"The CSV needs a Question column and an Answer column. Columns found: {found}.")
    topic_index = next((columns[name] for name in TOPIC_COLUMNS if name in columns), None)

    def cell(row: list[str], index: int | None) -> str:
        return row[index] if index is not None and index < len(row) else ""

    result = FaqResult(entries=[])
    # Row 1 is the header, as in Excel, so staff can find the row to edit.
    for row_number, row in enumerate(reader, start=2):
        question = clean_text(cell(row, columns[QUESTION_COLUMN]))
        answer = clean_answer(cell(row, columns[ANSWER_COLUMN]))
        topic = clean_topic(cell(row, topic_index))
        if not question or not answer:
            if any(value.strip() for value in row):  # blank lines aren't worth counting
                result.skipped += 1
            continue
        # The topic too: it is stored in every chunk's section title.
        reasons, approved = personal_details(f"{question}\n{answer}\n{topic}", approved_names)
        result.problems.extend((row_number, question, reason) for reason in reasons)
        result.approved_names.extend(name for name in approved if name not in result.approved_names)
        result.entries.append(FaqEntry(question=question, answer=answer, topic=topic))
    return result


def check_portal_url(url: str) -> str:
    """The FAQ's source link, trimmed; FaqError if it isn't on the Student Portal."""
    url = url.strip()
    if not url.lower().startswith(PORTAL_ADDRESS) or any(ch.isspace() for ch in url):
        raise FaqError(NOT_A_PORTAL_URL)
    return url


def faq_chunks(entries: list[FaqEntry], title: str) -> list[Chunk]:
    """One chunk per question and answer, never split."""
    return [
        Chunk(
            text=f"Q: {entry.question}\nA: {entry.answer}",
            section_title=" > ".join(part for part in (title, entry.topic, entry.question) if part),
            page_number=None,
            chunk_index=index,
        )
        for index, entry in enumerate(entries)
    ]


# ---------- Cleaning ----------


class _TextExtractor(HTMLParser):
    """HTML to plain text: block tags start a new line, list items get "- ",
    and each link is written out by link_text() once its closing tag is reached."""

    BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.link: str | None = None
        self.link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("- ")
        if tag == "a":
            self.link = dict(attrs).get("href") or ""
            self.link_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.link is not None:
            self.parts.append(link_text(self.link, "".join(self.link_text)))
            self.link = None
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        # A link's words are held back until its end tag: link_text() decides what to write.
        if self.link is not None:
            self.link_text.append(data)
        else:
            self.parts.append(data)


def is_portal_link(href: str) -> bool:
    """A link visitors can't open: on aupp.sharepoint.com, or relative to it.
    The export writes portal files and pages as paths ("/:b:/s/Student_Portal/…",
    "/sites/Student_Portal/SitePages/…"), not full addresses."""
    href = href.strip()
    if PORTAL_URL.match(href):
        return True
    return bool(href) and not href.startswith("#") and not re.match(r"^[a-z][a-z0-9+.-]*:", href, re.IGNORECASE)


def link_text(href: str, text: str) -> str:
    """What a link becomes in plain text.

    - On the portal: a file name ("Guide.pdf") becomes the portal note; other
      words ("Pay Parking Fee") are kept, with the note after them.
    - A public address: the words, then the address if they don't show it.
    - An email: the words, then the address if they don't show it.
    """
    href = href.strip()
    words = text.replace("\xa0", " ").strip()
    if href.lower().startswith("mailto:"):
        address = href[len("mailto:") :]
        return words if address.lower() in words.lower() else f"{words} ({address})".strip()
    if is_portal_link(href):
        if not words or re.fullmatch(FILE_NAME, words, re.IGNORECASE) or LINK_PHRASE.search(words):
            return PORTAL_GUIDE
        return f"{words} {PORTAL_GUIDE}"
    if href.lower().startswith(("http://", "https://")) and href not in words:
        return f"{words} ({href})".strip()
    return words


def html_to_text(value: str) -> str:
    if "<" not in value and "&" not in value:
        return value
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    return "".join(parser.parts)


def clean_text(value: str) -> str:
    """Plain text on one line: no HTML, no zero-width characters, single spaces."""
    text = ZERO_WIDTH.sub("", html_to_text(value)).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def clean_answer(value: str) -> str:
    """Like clean_text, but keeps line breaks (lists, steps), at most one blank line in a row."""
    text = ZERO_WIDTH.sub("", html_to_text(value)).replace("\xa0", " ")
    text = LINK_PHRASE.sub(PORTAL_GUIDE, text)
    text = PORTAL_URL.sub(PORTAL_GUIDE, text)
    text = DANGLING_LEAD_IN.sub("", text)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    # The note once, even if a link and its text both produced it.
    return re.sub(rf"(?:{re.escape(PORTAL_GUIDE)}\s*){{2,}}", PORTAL_GUIDE + " ", text).strip()


def clean_topic(value: str) -> str:
    """The topic, or several joined with ", ". The export writes them as a JSON
    list ('["Rean"]', '["Rean", "Fees"]'); older SharePoint exports use ";#"."""
    value = value.strip()
    parts: list[str] | None = None
    if value.startswith("["):
        try:
            parts = [str(part) for part in json.loads(value)]
        except (ValueError, TypeError):
            parts = None  # not a JSON list after all
    if parts is None:
        parts = re.split(r";#|;", value)
    cleaned = [clean_text(part) for part in parts]
    return ", ".join(part for part in cleaned if part)


# ---------- Personal details ----------


def personal_details(text: str, approved_names: Sequence[str] = ()) -> tuple[list[str], list[str]]:
    """Why the text can't be published as it is (a named person who isn't
    approved, or a mobile number), and the approved names it contains."""
    approved_keys = {name_key(name) for name in approved_names}
    reasons, approved = [], []
    for match in PERSON_TITLE.finditer(text):
        if name_key(match.group(0)) in approved_keys:
            approved.append(match.group(0))
        else:
            reasons.append(f'names a person ("{match.group(0)}")')
    for match in PHONE_CANDIDATE.finditer(text):
        area_code = phone_area_code(match.group(0))
        if area_code and area_code not in OFFICE_AREA_CODES:
            reasons.append(f'gives a mobile phone number ("{match.group(0).strip()}")')
    return reasons, approved


def name_key(name: str) -> str:
    """ "Mr. Bora", "mr bora" and "MR.  Bora" all give "mr bora". """
    return re.sub(r"\s+", " ", name.replace(".", " ")).strip().lower()


def phone_area_code(candidate: str) -> str | None:
    """The first two digits after +855 or 0 ("097 123 4567" -> "97"), or None
    if it isn't a phone number (a Cambodian number then has 8 or 9 digits)."""
    digits = re.sub(r"\D", "", candidate)
    digits = digits[3:] if digits.startswith("855") else digits[1:]
    return digits[:2] if len(digits) in (8, 9) else None


def describe_problems(problems: list[tuple[int, str, str]]) -> str:
    rows = {row for row, _, _ in problems}
    lines = [
        f"Not imported: {'1 row names a person or gives' if len(rows) == 1 else f'{len(rows)} rows name a person or give'} "
        "a personal phone number. Please change them to an office (e.g. Student Support, "
        "studentsupport@aupp.edu.kh) in the CSV and upload it again. If a name is an official AUPP "
        "contact, a developer can add it to the FAQ_APPROVED_NAMES setting instead:"
    ]
    for row, question, reason in problems[:MAX_LISTED_PROBLEMS]:
        short = question if len(question) <= 80 else question[:79] + "…"
        lines.append(f'- Row {row}, "{short}": {reason}')
    if len(problems) > MAX_LISTED_PROBLEMS:
        lines.append(f"- … and {len(problems) - MAX_LISTED_PROBLEMS} more")
    return "\n".join(lines)
