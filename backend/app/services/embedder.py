"""Turn text into embedding vectors.

The rest of the app only uses `get_embedder()`, `embed_question()`,
`embed_in_batches()` and the `Embedder` interface, so a new provider can be
added here without touching any other file.

Ingestion and retrieval both go through `get_embedder()`, so chunks and
questions are always embedded by the same configured model.
"""

import time
from functools import lru_cache
from typing import Protocol

from langchain_core.embeddings import Embeddings

from app.config import get_settings
from app.services.retry import call_with_retry


class Embedder(Protocol):
    model_id: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class MissingApiKeyError(Exception):
    pass


class MissingLocalPackagesError(Exception):
    pass


# Free-tier quotas are counted per minute. Ingestion can wait for the window
# to reset (20 s, then 40 s); a chat question should fail fast instead.
DOCUMENT_RETRY_BASE_SECONDS = 20.0
QUERY_RETRY_BASE_SECONDS = 2.0

# BGE models are trained to match questions that start with this instruction
# against passages that don't, so it goes on questions only, never on chunks.
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class LangChainEmbedder:
    """Wraps any LangChain embeddings class and retries rate-limit errors."""

    def __init__(self, model_id: str, embeddings: Embeddings, query_prefix: str = "") -> None:
        self.model_id = model_id
        self._embeddings = embeddings
        self._query_prefix = query_prefix

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return call_with_retry(
            lambda: self._embeddings.embed_documents(texts), DOCUMENT_RETRY_BASE_SECONDS
        )

    def embed_query(self, text: str) -> list[float]:
        return call_with_retry(
            lambda: self._embeddings.embed_query(self._query_prefix + text),
            QUERY_RETRY_BASE_SECONDS,
        )


def _gemini_embedder() -> LangChainEmbedder:
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    settings = get_settings()
    if not settings.google_api_key:
        raise MissingApiKeyError("GOOGLE_API_KEY is not set in backend/.env")
    # The class uses task type RETRIEVAL_DOCUMENT for documents and
    # RETRIEVAL_QUERY for questions, which is what Google recommends for search.
    embeddings = GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model, google_api_key=settings.google_api_key
    )
    return LangChainEmbedder(settings.embedding_model_id, embeddings)


def _openai_embedder() -> LangChainEmbedder:
    from langchain_openai import OpenAIEmbeddings

    settings = get_settings()
    if not settings.openai_api_key:
        raise MissingApiKeyError("OPENAI_API_KEY is not set in backend/.env")
    # max_retries=0: our own call_with_retry handles rate limits for every provider.
    embeddings = OpenAIEmbeddings(
        model=settings.embedding_model, api_key=settings.openai_api_key, max_retries=0
    )
    return LangChainEmbedder(settings.embedding_model_id, embeddings)


def _local_embedder() -> LangChainEmbedder:
    """A model that runs on this computer (local development only: needs
    requirements-local.txt, and PyTorch is too big for Render's free tier)."""
    try:
        from langchain_huggingface import HuggingFaceEmbeddings
    except ImportError as exc:
        raise MissingLocalPackagesError(
            "EMBEDDING_PROVIDER=local needs extra packages: pip install -r requirements-local.txt"
        ) from exc

    settings = get_settings()
    # Normalised vectors make cosine distance behave as the model was trained.
    embeddings = HuggingFaceEmbeddings(
        model_name=settings.embedding_model, encode_kwargs={"normalize_embeddings": True}
    )
    prefix = BGE_QUERY_PREFIX if "bge" in settings.embedding_model.lower() else ""
    return LangChainEmbedder(settings.embedding_model_id, embeddings, query_prefix=prefix)


PROVIDERS = {
    "gemini": _gemini_embedder,
    "openai": _openai_embedder,
    "local": _local_embedder,
}


@lru_cache
def get_embedder() -> Embedder:
    return PROVIDERS[get_settings().embedding_provider]()


@lru_cache(maxsize=512)
def embed_question(question: str) -> tuple[float, ...]:
    """Embed a chat question. Repeated questions (e.g. the suggested ones) are
    answered from this cache. A tuple, so the cached value can't be changed by a caller."""
    return tuple(get_embedder().embed_query(question))


def embed_in_batches(texts: list[str]) -> list[list[float]]:
    """Embed many texts in batches with a pause between them (ingestion only),
    so we stay inside a free tier's requests-per-minute limit.
    A local model has no limit: set EMBED_BATCH_PAUSE_SECONDS=0."""
    settings = get_settings()
    embedder = get_embedder()
    vectors: list[list[float]] = []
    for start in range(0, len(texts), settings.embed_batch_size):
        if start > 0 and settings.embed_batch_pause_seconds > 0:
            time.sleep(settings.embed_batch_pause_seconds)
        vectors.extend(embedder.embed_documents(texts[start : start + settings.embed_batch_size]))
    return vectors
