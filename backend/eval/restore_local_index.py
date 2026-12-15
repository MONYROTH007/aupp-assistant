"""Copy the deployed index into a local Chroma folder, without any embedding calls.

The evaluation's retrieval check runs in this process, so it needs the same
Gemini vectors as Render. They are saved in Neon (document_chunks.embedding),
so this copies them into a fresh local collection, the same way Render
restores its index on startup. Documents without saved vectors are listed,
not embedded.

Usage, from backend/ with the Gemini settings exported (eval/run_gemini_eval.sh
does this for you):
    python -m eval.restore_local_index
"""

import sys

from app.config import get_settings
from app.database import SessionLocal
from app.models import Document
from app.services import ingestion, vector_store


def main() -> int:
    settings = get_settings()
    if settings.embedding_provider != "gemini":
        print("EMBEDDING_PROVIDER must be gemini (the deployed setup). Nothing changed.")
        return 1
    if "localhost" in settings.database_url or "127.0.0.1" in settings.database_url:
        print("DATABASE_URL points at the local database, not Neon. Nothing changed.")
        return 1
    if settings.chroma_path.name in ("chroma", "chroma-neon"):
        print(f"Refusing to reset {settings.chroma_path}: use a separate folder such as data/chroma-eval.")
        return 1

    vector_store.reset_collection()
    with SessionLocal() as db:
        missing = ingestion.restore_index(db)
        db.commit()
        missing_titles = [db.get(Document, document_id).title for document_id in missing]

    print(f"Local index {settings.chroma_path} ({settings.chroma_collection}): "
          f"{vector_store.get_collection().count()} chunks restored from Neon")
    if missing_titles:
        print(f"{len(missing_titles)} documents have no saved Gemini vectors (not indexed on Render either):")
        for title in missing_titles:
            print(f"  - {title}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
