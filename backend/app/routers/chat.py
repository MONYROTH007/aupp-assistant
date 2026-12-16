import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.dependencies import get_db, limiter
from app.schemas import ChatRequest, ChatResponse
from app.services import ingestion, rag_service
from app.services.retry import DailyQuotaError, RateLimitError

router = APIRouter(prefix="/api/chat", tags=["chat"])
logger = logging.getLogger(__name__)

BUSY_MESSAGE = "The assistant is busy, please try again in a minute."
DAILY_LIMIT_MESSAGE = "The assistant has reached its daily limit. Please try again later."
SESSION_NOT_FOUND_MESSAGE = "This conversation could not be found. Please start a new chat."
GENERIC_ERROR_MESSAGE = "Sorry, something went wrong while answering. Please try again."
STARTING_MESSAGE = "The assistant is starting up. Please try again in a minute."


class EmptyAnswerError(Exception):
    pass


@router.post("", response_model=ChatResponse)
@limiter.limit(get_settings().chat_rate_limit)
def chat(request: Request, body: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    """Answer one question from AUPP sources (no streaming). No login needed."""
    # `request` is not used here, but slowapi needs it to find the client's IP.
    _check_ready()
    try:
        return rag_service.answer_question(db, body.message, body.session_id)
    except Exception as exc:
        status_code, message = _describe_failure(exc)
        raise HTTPException(status_code, message)


@router.post(
    "/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Server-sent events"}},
)
@limiter.limit(get_settings().chat_rate_limit)
def chat_stream(request: Request, body: ChatRequest) -> StreamingResponse:
    """Answer one question as server-sent events. No login needed.

    Events, in order: session, token (repeated), sources, then suggestions
    (only after small talk or a refusal), done (with the reply's intent, if any).
    On failure: a single error event, then the stream ends.
    """
    _check_ready()  # before the stream starts, so the client gets a plain 503
    return StreamingResponse(
        _answer_events(body),
        media_type="text/event-stream",
        # Stops proxies (nginx, Render) from holding tokens back until the end.
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


def _answer_events(body: ChatRequest) -> Iterator[str]:
    """Run the chat pipeline and yield each step as an SSE event.

    The generator opens its own DB session because it keeps running after the
    route function has returned. If the client disconnects, the server stops
    asking this generator for events, so the code after the last token (saving
    the answer) never runs: nothing is saved for an unfinished answer.
    """
    with SessionLocal() as db:
        try:
            turn = rag_service.start_turn(db, body.message, body.session_id)
            yield _sse("session", {"session_id": str(turn.session.id)})

            pieces: list[str] = []
            for piece in rag_service.stream_answer(turn):
                pieces.append(piece)
                yield _sse("token", {"token": piece})
            answer = "".join(pieces).strip()
            if not answer:
                raise EmptyAnswerError("The model returned an empty answer")

            sources = rag_service.answer_sources(turn, answer)
            yield _sse("sources", {"sources": [source.model_dump() for source in sources]})
            if suggestions := rag_service.suggestions_for(turn, answer):
                yield _sse("suggestions", {"suggestions": suggestions})

            message = rag_service.finish_turn(db, turn, answer)
            intent = message.intent.value if message.intent else None
            yield _sse("done", {"message_id": str(message.id), "intent": intent})
        except Exception as exc:
            _, message_text = _describe_failure(exc)
            yield _sse("error", {"message": message_text})


def _check_ready() -> None:
    """Refuse questions while the index is being restored after a restart: an
    answer searched in a half-filled index could be wrong, and would be cached."""
    if ingestion.is_restoring():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, STARTING_MESSAGE)


def _sse(event: str, data: dict) -> str:
    """One server-sent event: a name, a JSON data line, and a blank line to end it."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _describe_failure(exc: Exception) -> tuple[int, str]:
    """Log the error and turn it into an HTTP status and a plain-English message."""
    if isinstance(exc, rag_service.SessionNotFoundError):
        return status.HTTP_404_NOT_FOUND, SESSION_NOT_FOUND_MESSAGE
    # DailyQuotaError is a kind of RateLimitError, so it must be checked first.
    if isinstance(exc, DailyQuotaError):
        logger.warning("Chat failed: daily free-tier quota used up. Provider said: %s", _provider_detail(exc))
        return status.HTTP_503_SERVICE_UNAVAILABLE, DAILY_LIMIT_MESSAGE
    if isinstance(exc, RateLimitError):
        logger.warning("Chat failed: rate limit after retries. Provider said: %s", _provider_detail(exc))
        return status.HTTP_503_SERVICE_UNAVAILABLE, BUSY_MESSAGE
    logger.error("Chat request failed", exc_info=exc)
    return status.HTTP_500_INTERNAL_SERVER_ERROR, GENERIC_ERROR_MESSAGE


def _provider_detail(exc: Exception) -> str:
    """The AI provider's own error text, which says which quota ran out."""
    return str(exc.__cause__ or exc)[:500]
