"""Shared FastAPI dependencies: the database session, the rate limiter, and who is logged in."""

from collections.abc import Generator

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import User, UserRole
from app.security import read_access_token

# Counts requests per client IP address, in memory. Used on the chat endpoints.
limiter = Limiter(key_func=get_remote_address)

# Reads "Authorization: Bearer <token>". auto_error=False: a missing token is
# allowed here, and each dependency below decides what that means.
_bearer = HTTPBearer(auto_error=False)

NOT_LOGGED_IN = "Please log in to continue."
NOT_ADMIN = "Only administrators can do this."


def get_db() -> Generator[Session, None, None]:
    """Open a DB session for one request and always close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    """The logged-in staff member, or None if there is no valid token.
    An expired or invalid token counts as no token."""
    if credentials is None:
        return None
    user_id = read_access_token(credentials.credentials)
    return db.get(User, user_id) if user_id else None


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    """The logged-in user; 401 if there is none."""
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, NOT_LOGGED_IN, headers={"WWW-Authenticate": "Bearer"}
        )
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    """The logged-in user if they are an admin; 403 otherwise."""
    if user.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NOT_ADMIN)
    return user
