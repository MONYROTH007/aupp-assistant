"""Staff login for the admin dashboard.

Visitors never log in: the chatbot sits on the public AUPP website, where
everything is free to browse. Accounts are made only with the create_admin
script, so there is no registration route.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.dependencies import NOT_ADMIN, get_current_user, get_db, limiter
from app.models import User, UserRole
from app.schemas import LoginRequest, TokenResponse, UserOut
from app.security import create_access_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

WRONG_LOGIN = "Incorrect email or password."
TOO_MANY_LOGINS = "Too many login attempts. Please wait a minute and try again."


@router.post("/login", response_model=TokenResponse)
@limiter.limit(get_settings().login_rate_limit)
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Every attempt counts towards the limit, so passwords can't be guessed quickly."""
    # `request` is not used here, but slowapi needs it to find the client's IP.
    user = db.scalar(select(User).where(User.email == body.email))
    # The same message whether the email or the password is wrong, so the
    # login form can't be used to find out who has an account.
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, WRONG_LOGIN)
    # Only staff (admins) have a use for logging in.
    if user.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NOT_ADMIN)
    return _token_for(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


def _token_for(user: User) -> TokenResponse:
    return TokenResponse(access_token=create_access_token(user), user=UserOut.model_validate(user))
