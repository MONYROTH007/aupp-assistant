"""Pydantic request/response models. Each stage adds the schemas it needs."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import (
    DocumentStatus,
    DocumentType,
    FeedbackRating,
    FeedbackReason,
    IngestionStatus,
    UserRole,
)

MAX_QUESTION_LENGTH = 1000


# ---------- Health ----------

class ComponentHealth(BaseModel):
    status: Literal["ok", "error"]
    detail: str | None = None


class HealthResponse(BaseModel):
    # "starting": the index is being restored after a restart; chat answers 503
    # until it is back. "indexing": everything works, but documents are being
    # (re)indexed, so answers from those documents may be missing.
    status: Literal["ok", "starting", "indexing", "degraded"]
    database: ComponentHealth
    vector_store: ComponentHealth


# ---------- Chat ----------

class ChatRequest(BaseModel):
    # The example /docs pre-fills. Without it, /docs would invent a session_id
    # that does not exist, and the request would fail with 404.
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"message": "How much is tuition per year?"}]}
    )

    message: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)
    # Leave out to start a new conversation.
    session_id: uuid.UUID | None = None

    @field_validator("message")
    @classmethod
    def strip_and_require_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Please type a question.")
        return value


class Source(BaseModel):
    """One retrieved chunk. sources[0] is the chunk the answer cites as [1], and so on."""

    title: str
    url: str
    page_number: int | None = None
    section_title: str | None = None
    # "webpage", "pdf" or "faq". The frontend labels FAQ sources "AUPP Student
    # Portal (AUPP login required)". None in answers saved before 17 Dec 2026.
    document_type: str | None = None


class ChatResponse(BaseModel):
    session_id: uuid.UUID
    message_id: uuid.UUID
    answer: str
    sources: list[Source]
    was_refusal: bool
    # Three questions to offer after small talk or a refusal; empty otherwise.
    suggestions: list[str] = []
    # Set for replies made without the LLM: "greeting", "thanks", "goodbye" or
    # "about_assistant" / "everyday" / "general" (chat_messages.intent). None for answers and refusals.
    intent: str | None = None


# ---------- Feedback ----------

MAX_FEEDBACK_COMMENT_LENGTH = 1000


class FeedbackRequest(BaseModel):
    chat_message_id: uuid.UUID
    rating: FeedbackRating
    # Only used with "not_helpful"; ignored for "helpful".
    reason: FeedbackReason | None = None
    comment: str | None = Field(default=None, max_length=MAX_FEEDBACK_COMMENT_LENGTH)

    @field_validator("comment")
    @classmethod
    def blank_comment_is_none(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return value.strip()


class FeedbackResponse(BaseModel):
    id: uuid.UUID
    chat_message_id: uuid.UUID
    rating: FeedbackRating
    reason: FeedbackReason | None


# ---------- Auth ----------

class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        return value.lower()


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: UserRole


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


# ---------- Documents (admin) ----------

class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    source_url: str
    document_type: DocumentType
    status: DocumentStatus
    version: int
    last_indexed_at: datetime | None
    created_at: datetime
    chunk_count: int
    is_upload: bool
    last_message: str | None  # the latest ingestion log message


class RefreshRequest(BaseModel):
    # Leave out (or empty) to refresh every seed source.
    document_ids: list[uuid.UUID] | None = None


class IngestionStarted(BaseModel):
    message: str
    document_ids: list[uuid.UUID]


class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_index: int
    section_title: str | None
    page_number: int | None
    content: str


class IngestionLogOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    status: IngestionStatus
    message: str | None
    chunks_created: int
    started_at: datetime
    finished_at: datetime | None


# ---------- Admin ----------

class DailyCount(BaseModel):
    day: date
    questions: int


class TopQuestion(BaseModel):
    question: str
    count: int


class AnalyticsOut(BaseModel):
    total_questions: int
    total_answers: int
    refusals: int
    refusal_rate: float  # refusals / answers, 0 to 1
    helpful: int
    not_helpful: int
    helpful_ratio: float | None  # helpful / all ratings; None if there are no ratings yet
    questions_per_day: list[DailyCount]  # the last 30 days, oldest first, days without questions included
    top_questions: list[TopQuestion]


class FeedbackOut(BaseModel):
    id: uuid.UUID
    rating: FeedbackRating
    reason: FeedbackReason | None
    comment: str | None
    created_at: datetime
    question: str | None
    answer: str
