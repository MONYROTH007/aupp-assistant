from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.schemas import ComponentHealth, HealthResponse
from app.services.ingestion import is_restoring, job_is_running
from app.services.vector_store import get_collection

router = APIRouter(prefix="/api", tags=["health"])


@router.api_route("/ping", methods=["GET", "HEAD"])
def ping() -> dict[str, str]:
    """Keep-alive for an uptime monitor: keeps Render's free server awake.

    Touches neither Postgres nor Chroma, so pinging every few minutes doesn't
    stop Neon's free database from pausing when nobody is chatting."""
    return {"status": "ok"}


# HEAD too: free uptime monitors may send HEAD, which otherwise gets a 405.
@router.api_route("/health", methods=["GET", "HEAD"], response_model=HealthResponse)
def health(response: Response, db: Session = Depends(get_db)) -> HealthResponse:
    """Check that PostgreSQL and Chroma are reachable. Returns 503 if either fails.

    Otherwise 200, with status "starting" while the index is being restored
    after a restart (chat answers 503 until then; the website waits for "ok"),
    "indexing" while documents are being (re)indexed, or "ok"."""
    try:
        db.execute(text("SELECT 1"))
        database = ComponentHealth(status="ok")
    except Exception as exc:  # report any DB failure rather than crash
        database = ComponentHealth(status="error", detail=type(exc).__name__)

    try:
        chunk_count = get_collection().count()
        vector_store = ComponentHealth(status="ok", detail=f"{chunk_count} chunks indexed")
    except Exception as exc:
        vector_store = ComponentHealth(status="error", detail=type(exc).__name__)

    all_ok = database.status == "ok" and vector_store.status == "ok"
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    if not all_ok:
        overall = "degraded"
    elif is_restoring():
        overall = "starting"
    elif job_is_running():
        overall = "indexing"
    else:
        overall = "ok"
    return HealthResponse(
        status=overall,
        database=database,
        vector_store=vector_store,
    )
