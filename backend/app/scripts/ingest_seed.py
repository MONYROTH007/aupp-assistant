"""Ingest the official AUPP sources listed in app/seed_sources.py.

Usage, from backend/ with the venv active:
    python -m app.scripts.ingest_seed            # index the seed sources (embed once)
    python -m app.scripts.ingest_seed --reindex  # empty the index first, then re-index every
                                                 # document (seed sources and uploaded PDFs);
                                                 # needed after changing the embedding model.
                                                 # --rebuild does the same.

Embed once: if the vector index already has chunks and every document is indexed,
the script does nothing. If some sources are still pending or failed (for example
because a free-tier daily quota ran out), it runs again over all sources: those
already indexed are skipped without calling the embedding API, the rest are indexed.
Old chunks are always replaced, never duplicated.
"""

import argparse
import logging
import sys

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import DocumentStatus, IngestionStatus
from app.services import ingestion, vector_store


def _index_is_complete(db: Session) -> bool:
    """True if the index has chunks and every seed source is already indexed."""
    if vector_store.get_collection().count() == 0:
        return False
    documents = ingestion.sync_seed_documents(db)
    return all(document.status == DocumentStatus.indexed for document in documents)


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest the AUPP seed sources.")
    parser.add_argument(
        "--reindex",
        "--rebuild",
        dest="reindex",
        action="store_true",
        help="empty the vector index and re-index every document",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    with SessionLocal() as db:
        if args.reindex:
            print("Emptying the vector index, then re-indexing every document.")
            documents = ingestion.start_rebuild(db)
        elif _index_is_complete(db):
            print(
                f"The vector index already has {vector_store.get_collection().count()} chunks "
                "and every source is indexed. Nothing to do.\n"
                "To rebuild it: python -m app.scripts.ingest_seed --reindex"
            )
            return 0
        else:
            documents = ingestion.sync_seed_documents(db)

        logs = []
        for number, document in enumerate(documents, start=1):
            print(f"[{number}/{len(documents)}] {document.title}", flush=True)
            log = ingestion.ingest_document(db, document)
            print(f"    {log.status.value}: {log.message}", flush=True)
            logs.append(log)
            if log.message == ingestion.DAILY_QUOTA_MESSAGE:
                print(f"\nStopping: {len(documents) - number} sources were not attempted.")
                break

        failed = [log for log in logs if log.status == IngestionStatus.failed]
        print(
            f"\nDone: {len(logs) - len(failed)} succeeded, {len(failed)} failed. "
            f"Chunks in the vector index: {vector_store.get_collection().count()}"
        )
        for log in failed:
            print(f"  FAILED {log.document.source_url}: {log.message}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
