"""Application settings, loaded from environment variables (and backend/.env)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# "local" runs the embedding model on this computer (local development only).
EmbeddingProvider = Literal["gemini", "openai", "local"]
LLMProvider = Literal["gemini", "openai"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_env: str = "development"
    cors_origins: str = "http://localhost:5173"

    # Database
    database_url: str = "postgresql+psycopg://aupp:aupp@localhost:5432/aupp_assistant"

    # Auth
    jwt_secret_key: str = "change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    # AI provider keys. Gemini (free tier) is the default; OpenAI is optional.
    google_api_key: str | None = None
    openai_api_key: str | None = None

    # Embeddings. Changing either value means the whole index must be rebuilt.
    embedding_provider: EmbeddingProvider = "gemini"
    embedding_model: str = "gemini-embedding-001"

    # Answering LLM
    llm_provider: LLMProvider = "gemini"
    llm_model: str = "gemini-3.5-flash-lite"

    # Vector store
    chroma_dir: str = "data/chroma"
    chroma_collection: str = "aupp_docs"

    # Ingestion
    # The AUPP site blocks the default python-requests user agent.
    scraper_user_agent: str = "AUPP-Assistant/1.0"
    fetch_timeout_seconds: int = 30
    chunk_size: int = 800
    chunk_overlap: int = 150
    # Small batches with a pause keep ingestion inside free-tier rate limits:
    # Gemini's free tier allows about 100 embeddings a minute (each chunk counts),
    # so 20 every 15 s is about 80 a minute. 2 s was too fast (429 warnings).
    embed_batch_size: int = 20
    embed_batch_pause_seconds: float = 15.0

    # Retrieval
    retrieval_top_k: int = 5
    retrieval_max_distance: float = 0.5
    chat_history_messages: int = 6
    # Answers kept for repeated questions (services/answer_cache.py); 0 turns the cache off.
    answer_cache_size: int = 500

    # Limits
    chat_rate_limit: str = "20/minute"
    # Staff login attempts per visitor (IP), against password guessing.
    login_rate_limit: str = "5/minute"
    max_upload_mb: int = 20

    # FAQ imports (services/faq_processor.py): people named in an answer, e.g.
    # "Mr. Bora, Ms. Dara", whom AUPP publishes as official contacts. Any other
    # named person stops the upload. Comma-separated; letter case and dots don't matter.
    faq_approved_names: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def faq_approved_name_list(self) -> list[str]:
        return [name.strip() for name in self.faq_approved_names.split(",") if name.strip()]

    @property
    def chroma_path(self) -> Path:
        path = Path(self.chroma_dir)
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def embedding_model_id(self) -> str:
        """Provider and model together, e.g. "gemini/gemini-embedding-001".

        Stored in the Chroma collection metadata so we can tell when the
        index was built with a different model.
        """
        return f"{self.embedding_provider}/{self.embedding_model}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
