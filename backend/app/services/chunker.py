"""Split documents into chunks for embedding.

Documents arrive already split into sections (one per heading). Long sections
are split again with LangChain's RecursiveCharacterTextSplitter, and every
chunk is prefixed with its section title so it still makes sense on its own.
"""

from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import get_settings


@dataclass
class Section:
    """A heading and the text under it. PDFs also record the page it came from."""

    title: str
    text: str
    page_number: int | None = None


@dataclass
class Chunk:
    text: str
    section_title: str
    page_number: int | None
    chunk_index: int


def _make_splitter() -> RecursiveCharacterTextSplitter:
    settings = get_settings()
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        # Paragraphs first, then lines. Table rows are single lines, so a row
        # is only ever cut if it alone is longer than chunk_size.
        separators=["\n\n", "\n", ". ", " ", ""],
    )


def chunk_sections(sections: list[Section]) -> list[Chunk]:
    splitter = _make_splitter()
    chunks: list[Chunk] = []
    for section in sections:
        for piece in splitter.split_text(section.text):
            chunks.append(
                Chunk(
                    text=f"{section.title}\n\n{piece}",
                    section_title=section.title,
                    page_number=section.page_number,
                    chunk_index=len(chunks),
                )
            )
    return chunks
