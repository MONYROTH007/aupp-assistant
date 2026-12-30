"""Find the chunks most similar to a question."""

import re
from dataclasses import dataclass
from datetime import date

from app.config import get_settings
from app.schemas import Source
from app.seed_sources import SEED_SOURCES
from app.services.dates import current_and_next_semester, today_in_cambodia
from app.services.embedder import embed_question
from app.services.programs import program_chunks, program_request
from app.services.scholarships import SCHOLARSHIP_PAGES, has_status, is_open_question
from app.services.vector_store import get_collection

# "next semester", "this term", "the upcoming semester", ...
RELATIVE_SEMESTER = re.compile(
    r"\b(next|upcoming|coming|following|current|this)\s+(semester|term)\b", re.IGNORECASE
)

# Questions about scholarships in general: "What scholarships does AUPP offer?",
# "Which scholarships are open?", "List all scholarships". The plural matters:
# "What is the Techo scholarship?" is about one scholarship.
SCHOLARSHIP_LIST = re.compile(r"\b(what|which|list|all|any|other)\b.*\bscholarships\b", re.IGNORECASE)
# The section with a scholarship's opening and closing dates.
APPLICATION_PERIOD = "> Application Period"

# Pages are cut into small sections, so the top 5 often held only part of an answer
# (24 Dec 2026: 22 of 100 test answers were incomplete). The text around them is added:
# the whole page for the best web pages, the chunks before and after for PDFs and long pages.
WHOLE_PAGES = 2
WHOLE_PAGE_MAX_CHUNKS = 20
MAX_ADDED_CHUNKS = 24

def _page_url(title: str) -> str:
    return next(source.url for source in SEED_SOURCES if source.title == title)


# Topics whose official page the search can miss (found by tests on 24 Dec 2026):
# the page is added whenever the question names the topic.
TOPIC_PAGES = [
    # The address is a bare line, ranked below pages that talk about the campus.
    (
        r"\baddress\b|\blocation\b|\blocated\b"
        r"|\bwhere(?: is|'s|’s| are) (?:aupp|the (?:campus|university|school)|you)\b",
        _page_url("Contact Us"),
    ),
    # The full document list (with the transcript) for each kind of high school.
    (
        r"^(?!.*\b(?:master|mba|llm|mls|graduate|postgraduate|scholarship|loan))"
        r"(?=.*\b(?:bachelor|undergraduate|admission|apply|application))"
        r".*\b(?:documents?|requirements?|criteria)\b",
        _page_url("Admission Criteria"),
    ),
    # Every admission page mentions the test; only this one describes it.
    (r"\bEPT\b|\bplacement test\b", _page_url("AUPP English Placement Test")),
    (r"\bforeign(?:er|ers)?\b|\binternational (?:student|applicant)s?\b|\boverseas\b", _page_url("International Students")),
]

# Passages that contradict the figure chosen for the answer; chunks with one are left out.
# (Told to prefer the website's figure, the LLM still gave both in 3 of 4 tests.)
OVERRULED = (
    # Catalog 2026-2027, page 10. The FAQs page says 10%: use that for now (24 Dec 2026).
    "the second could get a 10-50% remission",
)

# Short names the search doesn't understand, written out for the search only.
SHORT_NAMES = {
    "EPT": "English Placement Test",
    "EPP": "English Preparatory Program",
    "GEPP": "Graduate English Preparatory Program",
    "LLM": "Master of Laws",
    "MLS": "Master of Legal Studies",
    "ETL": "Emerging Technology Lab",
    "SGA": "Student Government Association",
    "SOC": "Security Operations Center",
}


@dataclass
class RetrievedChunk:
    text: str
    # Cosine distance: 0 = same meaning; larger = less related.
    distance: float
    source: Source
    # Its place in its document.
    index: int | None = None


def retrieve(question: str) -> list[RetrievedChunk]:
    """Return the top-k chunks for the question, closest first.

    For "next semester" / "this semester" questions, only the current and next
    semesters' calendar chunks are searched (see semesters_meant). If none are
    indexed, the normal search is used.

    For questions about scholarships in general, the best chunk of every
    scholarship page and its application dates are added after the top-k (see _scholarship_chunks).

    For other questions, the text around the top-k is added after them (see _surrounding_chunks).

    General questions about faculties and majors aren't searched: they get fixed
    chunks of the current program pages (see services/programs.py). Nor are questions about
    which scholarships are open: they get each scholarship's dates (see services/scholarships.py).
    """
    settings = get_settings()
    collection = get_collection()
    if collection.count() == 0:
        return []

    if request := program_request(question):
        if chosen := program_chunks(collection, request):
            # Chosen, not searched for, so there is no distance: 0 passes the threshold.
            return [RetrievedChunk(text, 0.0, _to_source(metadata)) for text, metadata in chosen]

    if is_open_question(question):
        if chosen := _scholarship_status_chunks(collection):
            return chosen

    query = {
        "query_embeddings": [list(embed_question(with_full_names(question)))],
        "n_results": settings.retrieval_top_k,
        "include": ["documents", "metadatas", "distances"],
    }
    if semesters := semesters_meant(question):
        # Every calendar chunk starts with its section title, e.g.
        # "Academic Calendar Spring 2027 > Spring 2027 Semester" (see pdf_processor).
        labels = [{"$contains": f"{semester} Semester"} for semester in semesters]
        chunks = _to_chunks(collection.query(**query, where_document={"$or": labels}))
        if chunks:
            return chunks
    chunks = _to_chunks(collection.query(**query))
    if SCHOLARSHIP_LIST.search(question):
        found = {chunk.text for chunk in chunks}
        chunks += [chunk for chunk in _scholarship_chunks(collection, query) if chunk.text not in found]
        return chunks
    return chunks + _surrounding_chunks(collection, question, chunks)


def with_full_names(question: str) -> str:
    """"tell me about the EPT" -> "tell me about the English Placement Test (EPT)"."""
    pattern = rf"\b({'|'.join(SHORT_NAMES)})\b"
    return re.sub(pattern, lambda m: f"{SHORT_NAMES[m[0].upper()]} ({m[0].upper()})", question, flags=re.IGNORECASE)


def _surrounding_chunks(collection, question: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Text around the chunks found, so the answer can be complete. No embedding.
    Added after the top-k, so the closest chunk (for the threshold) stays first."""
    added: list[RetrievedChunk] = []
    seen = {(chunk.source.url, chunk.text) for chunk in chunks}

    def add(where: dict, distance: float, limit: int | None = None) -> None:
        found = collection.get(where=where, include=["documents", "metadatas"])
        rows = sorted(zip(found["documents"], found["metadatas"]), key=lambda row: row[1].get("chunk_index", 0))
        if limit is not None and len(rows) > limit:
            return
        for text, metadata in rows:
            source = _to_source(metadata)
            if (source.url, text) not in seen and not _is_overruled(text) and len(added) < MAX_ADDED_CHUNKS:
                seen.add((source.url, text))
                added.append(RetrievedChunk(text, distance, source))

    for pattern, url in TOPIC_PAGES:
        if re.search(pattern, question, re.IGNORECASE):
            add({"source_url": url}, chunks[0].distance)
    pages = list(dict.fromkeys(chunk.source.url for chunk in chunks if chunk.source.document_type == "webpage"))
    for url in pages[:WHOLE_PAGES]:
        add({"source_url": url}, chunks[0].distance, limit=WHOLE_PAGE_MAX_CHUNKS)
    for chunk in chunks:
        if chunk.source.document_type != "faq" and chunk.index is not None:  # an FAQ row is complete
            near = [chunk.index - 1, chunk.index + 1]
            add({"$and": [{"source_url": chunk.source.url}, {"chunk_index": {"$in": near}}]}, chunk.distance)
    return added


def _scholarship_chunks(collection, query: dict) -> list[RetrievedChunk]:
    """The closest chunk of each scholarship page, and its application dates.

    Each scholarship has its own page, but several chunks of the same few pages
    fill the top 5, so the answer named only some scholarships (22 Dec 2026).
    The dates are there so a closed scholarship isn't offered as open.
    """
    where = {"source_url": {"$in": SCHOLARSHIP_PAGES}}
    in_pages = len(collection.get(where=where, include=[])["ids"])
    if in_pages == 0:
        return []
    best: dict[str, RetrievedChunk] = {}
    periods: dict[str, RetrievedChunk] = {}
    for chunk in _to_chunks(collection.query(**{**query, "n_results": in_pages}, where=where)):
        if (chunk.source.section_title or "").endswith(APPLICATION_PERIOD) or has_status(chunk.text):
            periods.setdefault(chunk.source.url, chunk)
        else:
            best.setdefault(chunk.source.url, chunk)  # closest first, so the first one is the best
    # Each scholarship's dates right after its description.
    return [group[url] for url in SCHOLARSHIP_PAGES for group in (best, periods) if url in group]


def _scholarship_status_chunks(collection) -> list[RetrievedChunk]:
    """For each scholarship, the chunk with its application dates (or its first chunk).
    Chosen, not searched for: no embedding, and distance 0 passes the threshold."""
    found = collection.get(where={"source_url": {"$in": SCHOLARSHIP_PAGES}}, include=["documents", "metadatas"])
    rows = sorted(zip(found["documents"], found["metadatas"]), key=lambda row: row[1].get("chunk_index", 0))
    chosen: dict[str, RetrievedChunk] = {}
    for text, metadata in rows:
        chunk = RetrievedChunk(text, 0.0, _to_source(metadata))
        current = chosen.get(chunk.source.url)
        if current is None or (has_status(text) and not has_status(current.text)):
            chosen[chunk.source.url] = chunk
    return [chosen[url] for url in SCHOLARSHIP_PAGES if url in chosen]


def semesters_meant(question: str, today: date | None = None) -> list[str]:
    """The semesters a question means without naming them, e.g.
    ["Fall 2026", "Spring 2027"] for "When does the next semester start?"
    asked on 11 December 2026. Empty if the question names no relative semester.

    Searching by meaning alone can't do this: the 2027–2028 calendar looks as
    close to "next semester" as the Spring 2027 one. Both the current and next
    semesters are searched; the date in the prompt lets the model tell them apart.
    """
    if not RELATIVE_SEMESTER.search(question):
        return []
    return list(current_and_next_semester(today or today_in_cambodia()))


def _to_chunks(result: dict) -> list[RetrievedChunk]:
    return [
        RetrievedChunk(text=text, distance=distance, source=_to_source(metadata), index=metadata.get("chunk_index"))
        for text, metadata, distance in zip(
            result["documents"][0], result["metadatas"][0], result["distances"][0]
        )
        if not _is_overruled(text)
    ]


def _is_overruled(text: str) -> bool:
    return any(passage in text for passage in OVERRULED)


def _to_source(metadata: dict) -> Source:
    return Source(
        title=str(metadata["source_title"]),
        url=str(metadata["source_url"]),
        page_number=metadata.get("page_number"),
        section_title=metadata.get("section_title"),
        document_type=metadata.get("document_type"),
    )
