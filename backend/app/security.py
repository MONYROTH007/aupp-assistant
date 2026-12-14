"""Password hashing and JWT access tokens."""

import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import get_settings
from app.models import User

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# bcrypt only uses the first 72 bytes of a password.
MAX_PASSWORD_BYTES = 72


def hash_password(password: str) -> str:
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError("Password must be at most 72 bytes.")
    return _pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return False
    return _pwd_context.verify(password, password_hash)


def create_access_token(user: User) -> str:
    """A signed token saying who the user is and their role, valid for
    ACCESS_TOKEN_EXPIRE_MINUTES. The browser sends it as "Authorization: Bearer <token>"."""
    settings = get_settings()
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    claims = {"sub": str(user.id), "role": user.role.value, "exp": expires}
    return jwt.encode(claims, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def read_access_token(token: str) -> uuid.UUID | None:
    """The user id in a valid token; None if the token is forged, expired or malformed.

    Only the id is trusted: the caller loads the user from the database, so a
    role change (or a deleted account) takes effect at once.
    """
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        return uuid.UUID(claims["sub"])
    except (JWTError, KeyError, ValueError):
        return None
