"""FastAPI entry point. Run with: uvicorn app.main:app --reload (from backend/)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.config import get_settings
from app.dependencies import limiter
from app.routers import admin, auth, chat, documents, feedback, health
from app.services import ingestion, vector_store

settings = get_settings()
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # With the default secret anyone could sign an admin token, so refuse to start.
    if settings.app_env == "production" and settings.jwt_secret_key == "change-me":
        raise RuntimeError("Set JWT_SECRET_KEY to a long random value before running in production.")
    try:
        if warning := vector_store.embedding_model_warning():
            logger.warning(warning)
        # Render's free server starts with an empty disk: refill the index in the background.
        if ingestion.start_restore_if_empty():
            logger.warning("The vector index is empty: restoring it from the database in the background")
    except Exception as exc:  # a Chroma problem must not stop the API; /api/health reports it
        logger.warning("Could not check the vector index: %s", exc)
    yield


app = FastAPI(
    title="AUPP Assistant API",
    description="RAG chatbot answering questions from official AUPP sources.",
    version="0.1.0",
    lifespan=lifespan,
)

app.state.limiter = limiter


TOO_MANY_QUESTIONS = "You are sending questions too quickly. Please wait a minute and try again."


@app.exception_handler(RateLimitExceeded)
def too_many_requests(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    # The website shows this message as it is, so it must fit the page.
    is_login = request.url.path == "/api/auth/login"
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": auth.TOO_MANY_LOGINS if is_login else TOO_MANY_QUESTIONS},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(chat.router)
app.include_router(feedback.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(admin.router)
