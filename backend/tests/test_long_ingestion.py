"""A big PDF takes minutes to embed on the free tier. Neon closes a connection
that sits idle inside a transaction for 5 minutes, which made the 465-chunk
catalog fail after all its embeddings were made (22 Dec 2026)."""

from app.models import Document, DocumentStatus, DocumentType, IngestionStatus
from app.services import ingestion
from app.services.chunker import Chunk


def test_no_transaction_is_open_while_embedding(db, monkeypatch) -> None:
    document = Document(
        title="Big PDF",
        source_url="/api/documents/pytest-big-pdf/file",
        document_type=DocumentType.pdf,
        status=DocumentStatus.pending,
    )
    db.add(document)
    db.commit()
    open_while_embedding = []

    def fake_embed(texts):
        open_while_embedding.append(db.in_transaction())
        return [[0.0] for _ in texts]

    chunk = Chunk(text="Some text", section_title="Big PDF", page_number=1, chunk_index=0)
    monkeypatch.setattr(ingestion.vector_store, "ensure_embedding_model_matches", lambda: None)
    monkeypatch.setattr(ingestion.vector_store, "delete_document_chunks", lambda document_id: None)
    monkeypatch.setattr(ingestion.vector_store, "add_chunks", lambda **kwargs: None)
    monkeypatch.setattr(ingestion, "load_chunks", lambda document: [chunk])
    monkeypatch.setattr(ingestion, "embed_in_batches", fake_embed)

    log = ingestion.ingest_document(db, document)

    assert log.status == IngestionStatus.success, log.message
    assert open_while_embedding == [False]
