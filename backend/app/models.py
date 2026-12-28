"""Database tables.

Primary keys are UUIDs so IDs sent to the browser (e.g. chat session IDs)
cannot be guessed by counting.

Enum columns are stored as VARCHAR with a CHECK constraint (native_enum=False),
which keeps Alembic migrations simple if we add a value later.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, REAL
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


# ---------- Enums ----------

class UserRole(str, enum.Enum):
    user = "user"
    admin = "admin"


class MessageRole(str, enum.Enum):
    user = "user"
    assistant = "assistant"


class MessageIntent(str, enum.Enum):
    """Replies that don't come from AUPP sources, marked so analytics can count them.
    All are fixed text without the LLM (services/intents.py), except `general`."""

    greeting = "greeting"
    thanks = "thanks"
    goodbye = "goodbye"
    about_assistant = "about_assistant"  # "who are you", "is this accurate", "how up to date"…
    everyday = "everyday"  # "what day is it", "how are you", "tell me a joke"…
    general = "general"  # a labelled general answer by the LLM (services/general.py)


class FeedbackRating(str, enum.Enum):
    helpful = "helpful"
    not_helpful = "not_helpful"


class FeedbackReason(str, enum.Enum):
    incorrect = "incorrect"
    missing = "missing"
    unclear = "unclear"
    other = "other"


class DocumentType(str, enum.Enum):
    webpage = "webpage"
    pdf = "pdf"
    # A question-and-answer list exported from the AUPP Student Portal as CSV
    # (agreed 17 Dec 2026, with AUPP's permission).
    faq = "faq"


class DocumentStatus(str, enum.Enum):
    pending = "pending"
    indexed = "indexed"
    failed = "failed"


class IngestionStatus(str, enum.Enum):
    running = "running"
    success = "success"
    failed = "failed"


def _enum(enum_cls: type[enum.Enum], name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda e: [member.value for member in e],
    )


# ---------- Tables ----------

class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(_enum(UserRole, "user_role"), default=UserRole.user)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    sessions: Mapped[list["ChatSession"]] = relationship(back_populates="user")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Nullable: anonymous visitors can chat without an account.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(120), default="New chat")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User | None] = relationship(back_populates="sessions")
    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chat_sessions.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[MessageRole] = mapped_column(_enum(MessageRole, "message_role"))
    content: Mapped[str] = mapped_column(Text)
    # List of {"title", "url", "page_number", "section_title"} for assistant answers.
    sources: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    was_refusal: Mapped[bool] = mapped_column(Boolean, default=False)
    # Set on replies made without the LLM (small talk, questions about the
    # assistant); NULL for ordinary answers and for questions.
    intent: Mapped[MessageIntent | None] = mapped_column(_enum(MessageIntent, "message_intent"))
    # clock_timestamp() is the time of the insert itself; now() is the start of
    # the transaction, so messages saved in one transaction (as in the tests)
    # would tie and the conversation order would be lost. Set by SQLAlchemy on
    # insert, so the table (and its migration) is unchanged.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=func.clock_timestamp()
    )

    session: Mapped[ChatSession] = relationship(back_populates="messages")
    feedback: Mapped[list["Feedback"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    chat_message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    rating: Mapped[FeedbackRating] = mapped_column(_enum(FeedbackRating, "feedback_rating"))
    reason: Mapped[FeedbackReason | None] = mapped_column(_enum(FeedbackReason, "feedback_reason"))
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    message: Mapped[ChatMessage] = relationship(back_populates="feedback")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(255))
    # Web pages: the page URL. Uploaded PDFs: the original file name may be used instead.
    source_url: Mapped[str] = mapped_column(String(1000), unique=True)
    document_type: Mapped[DocumentType] = mapped_column(_enum(DocumentType, "document_type"))
    status: Mapped[DocumentStatus] = mapped_column(
        _enum(DocumentStatus, "document_status"), default=DocumentStatus.pending
    )
    version: Mapped[int] = mapped_column(Integer, default=0)
    last_indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    ingestion_logs: Mapped[list["IngestionLog"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    # Only uploaded PDFs have a stored file; seed sources are fetched from their URL.
    file: Mapped["DocumentFile | None"] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentFile(Base):
    """The bytes of an uploaded PDF.

    Kept in Postgres rather than on disk because free hosting (Render) wipes
    the disk on every restart, and the index is rebuilt from these files.
    """

    __tablename__ = "document_files"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), unique=True
    )
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    size_bytes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    document: Mapped[Document] = relationship(back_populates="file")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    chroma_id: Mapped[str] = mapped_column(String(100), unique=True)
    content: Mapped[str] = mapped_column(Text)
    page_number: Mapped[int | None] = mapped_column(Integer)
    section_title: Mapped[str | None] = mapped_column(String(500))
    chunk_index: Mapped[int] = mapped_column(Integer)
    # A copy of the chunk's vector, so an index wiped by a free-tier restart can be
    # refilled without calling the embedding API again (agreed 11 Dec 2026).
    # Only valid for the model that made it, so that model's name is stored too.
    embedding: Mapped[list[float] | None] = mapped_column(ARRAY(REAL))
    embedding_model: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    document: Mapped[Document] = relationship(back_populates="chunks")


class IngestionLog(Base):
    __tablename__ = "ingestion_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[IngestionStatus] = mapped_column(_enum(IngestionStatus, "ingestion_status"))
    message: Mapped[str | None] = mapped_column(Text)
    chunks_created: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    document: Mapped[Document] = relationship(back_populates="ingestion_logs")
