"""Broad overview questions ("Tell me about AUPP", "overview"), agreed 16 Dec 2026.

Searching for the question itself finds pages that are only loosely about
everything (on 16 Dec 2026 "Tell me about AUPP" got student life, the
disciplinary procedure and the library, but no programs or tuition). Instead,
fixed topic searches each give 2 chunks, and the normal grounded prompt asks
for one short section per topic, with citations.

Each search goes through the normal retrieve(), whose question embeddings are
cached in memory (embedder.embed_question), so each topic is embedded once per
server start, and the overview question itself is never embedded.

The searches were chosen on 16 Dec 2026 against the Gemini index: each one's
top chunks are the right pages, at distances 0.18-0.23 (threshold 0.40).
"""

from dataclasses import dataclass

from app.config import get_settings
from app.services.retriever import RetrievedChunk, retrieve


@dataclass(frozen=True)
class OverviewTopic:
    heading: str
    # One search gives its top 2 chunks; two searches give their top chunk each.
    searches: tuple[str, ...]


CHUNKS_PER_TOPIC = 2

OVERVIEW_TOPICS = [
    OverviewTopic("Admissions", ("AUPP bachelor's admission process",)),
    # Bachelor's and master's separately: one search found only the bachelor's list.
    OverviewTopic("Programs", ("AUPP bachelor's degree programs", "AUPP master's degree programs")),
    OverviewTopic("Tuition", ("AUPP tuition and fees per year",)),
    OverviewTopic("Scholarships and financial aid", ("AUPP scholarships", "AUPP student loans and financial aid")),
    OverviewTopic(
        "Campus and contact",
        ("Where is the AUPP campus and how do I contact AUPP?", "AUPP Office of Admissions phone and email"),
    ),
]

# Added by the server after the model's answer, so it is always there, once.
OVERVIEW_CLOSING = "Ask me more about any of these."

# All overview questions share one answer-cache entry ("Tell me about AUPP",
# "overview", "What is AUPP?"...): the first overview of the day costs one
# Gemini answer, the rest are free.
OVERVIEW_CACHE_KEY = "overview of aupp"

OVERVIEW_INSTRUCTION = """The question asks for a general overview of AUPP. The context is grouped by topic.
Write one short section per topic, in the order given, each starting with a Markdown heading
(### and the topic name), then one to three sentences that summarise that topic's context, with citations.
Leave out a topic whose context says nothing useful. Do not add an introduction or a closing line."""


@dataclass(frozen=True)
class TopicChunks:
    heading: str
    chunks: list[RetrievedChunk]


def overview_chunks() -> list[TopicChunks]:
    """The chunks for each topic, closest first. Chunks further than
    RETRIEVAL_MAX_DISTANCE are left out (so the model can't fill a topic from
    weak matches), and a topic with no chunks left is left out altogether.
    A chunk already used for an earlier topic is not repeated."""
    max_distance = get_settings().retrieval_max_distance
    seen: set[tuple[str, str]] = set()
    topics = []
    for topic in OVERVIEW_TOPICS:
        per_search = CHUNKS_PER_TOPIC // len(topic.searches)
        chunks = []
        for search in topic.searches:
            close = [chunk for chunk in retrieve(search) if chunk.distance <= max_distance]
            fresh = [chunk for chunk in close if (chunk.source.url, chunk.text) not in seen]
            for chunk in fresh[:per_search]:
                seen.add((chunk.source.url, chunk.text))
                chunks.append(chunk)
        if chunks:
            topics.append(TopicChunks(topic.heading, chunks))
    return topics
