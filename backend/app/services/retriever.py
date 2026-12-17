"""Find the chunks most similar to a question."""

import re
from dataclasses import dataclass
from datetime import date

from app.config import get_settings
from app.schemas import Source
from app.services.dates import current_and_next_semester, today_in_cambodia
from app.services.embedder import embed_question
from app.services.vector_store import get_collection

# "next semester", "this term", "the upcoming semester", ...
RELATIVE_SEMESTER = re.compile(
    r"\b(next|upcoming|coming|following|current|this)\s+(semester|term)\b", re.IGNORECASE
)


@dataclass
class RetrievedChunk:
    text: str
    # Cosine distance: 0 = same meaning; larger = less related.
    distance: float
    source: Source


def retrieve(question: str) -> list[RetrievedChunk]:
    """Return the top-k chunks for the question, closest first.

    For "next semester" / "this semester" questions, only the current and next
    semesters' calendar chunks are searched (see semesters_meant). If none are
    indexed, the normal search is used.
    """
    settings = get_settings()
    collection = get_collection()
    if collection.count() == 0:
        return []

    query = {
        "query_embeddings": [list(embed_question(question))],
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
    return _to_chunks(collection.query(**query))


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
        RetrievedChunk(text=text, distance=distance, source=_to_source(metadata))
        for text, metadata, distance in zip(
            result["documents"][0], result["metadatas"][0], result["distances"][0]
        )
    ]


def _to_source(metadata: dict) -> Source:
    return Source(
        title=str(metadata["source_title"]),
        url=str(metadata["source_url"]),
        page_number=metadata.get("page_number"),
        section_title=metadata.get("section_title"),
        document_type=metadata.get("document_type"),
    )
