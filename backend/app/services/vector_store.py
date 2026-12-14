"""Access to the Chroma vector store (one collection, cosine distance).

The collection's metadata records which embedding model built the index.
Vectors from different models cannot be compared, so if the configured model
changes the whole index must be rebuilt.
"""

import logging
import uuid
from functools import lru_cache

import chromadb
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection
from chromadb.config import Settings as ChromaSettings
from chromadb.errors import NotFoundError

from app.config import get_settings

logger = logging.getLogger(__name__)

EMBEDDING_MODEL_KEY = "embedding_model"


class EmbeddingModelMismatchError(Exception):
    pass


@lru_cache
def get_chroma_client() -> ClientAPI:
    settings = get_settings()
    settings.chroma_path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=str(settings.chroma_path),
        settings=ChromaSettings(anonymized_telemetry=False),
    )


def get_collection() -> Collection:
    """Return the AUPP collection, creating it (cosine distance) if missing.

    A new collection is tagged with the configured embedding model. An empty
    collection without a tag (e.g. created by the health check before any
    ingestion) is tagged too.
    """
    settings = get_settings()
    client = get_chroma_client()
    try:
        collection = client.get_collection(settings.chroma_collection)
    except NotFoundError:
        return client.create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": "cosine", EMBEDDING_MODEL_KEY: settings.embedding_model_id},
        )
    if stored_embedding_model(collection) is None and collection.count() == 0:
        # Only the custom key is passed: Chroma refuses changes to hnsw:space.
        collection.modify(metadata={EMBEDDING_MODEL_KEY: settings.embedding_model_id})
    return collection


def stored_embedding_model(collection: Collection) -> str | None:
    return (collection.metadata or {}).get(EMBEDDING_MODEL_KEY)


def embedding_model_warning() -> str | None:
    """A message for the admin if the index was built with another model, else None."""
    collection = get_collection()
    stored = stored_embedding_model(collection)
    configured = get_settings().embedding_model_id
    if collection.count() > 0 and stored != configured:
        return (
            f"The vector index was built with embedding model '{stored}', but the app is "
            f"configured for '{configured}'. Search results will be wrong until you "
            "re-index: python -m app.scripts.ingest_seed --reindex"
        )
    return None


def ensure_embedding_model_matches() -> None:
    """Refuse to add vectors from a different model to an existing index."""
    if message := embedding_model_warning():
        raise EmbeddingModelMismatchError(message)


def reset_collection() -> None:
    """Delete every vector. Used when rebuilding the whole index."""
    client = get_chroma_client()
    try:
        client.delete_collection(get_settings().chroma_collection)
    except NotFoundError:
        pass


def add_chunks(
    ids: list[str],
    texts: list[str],
    embeddings: list[list[float]],
    metadatas: list[dict[str, str | int]],
) -> None:
    get_collection().add(ids=ids, documents=texts, embeddings=embeddings, metadatas=metadatas)


def document_chunk_ids(document_id: uuid.UUID) -> list[str]:
    """The Chroma ids of one document's chunks."""
    return get_collection().get(where={"document_id": str(document_id)}, include=[])["ids"]


def delete_document_chunks(document_id: uuid.UUID) -> None:
    get_collection().delete(where={"document_id": str(document_id)})
