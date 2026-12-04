"""Password hashing, access tokens and the current user."""

import os
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import Select, false, select
from sqlalchemy.orm import Session

from ticket_api import errors, models
from ticket_api.database import get_session

ALGORITHM = "HS256"
ISSUER = "ticket-api"
MINIMUM_SECRET_LENGTH = 32

hasher = PasswordHasher()  # Argon2id with a random salt for each password
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)


def jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < MINIMUM_SECRET_LENGTH:
        raise RuntimeError(f"Set JWT_SECRET to at least {MINIMUM_SECRET_LENGTH} characters.")
    return secret


def token_lifetime() -> timedelta:
    return timedelta(minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "30")))


# Checked for unknown emails, so both failures take about the same time.
_UNUSED_HASH = hasher.hash(os.urandom(16).hex())


def authenticate(db: Session, email: str, password: str) -> models.User | None:
    user = db.scalar(select(models.User).where(models.User.email == email.strip().lower()))
    try:
        hasher.verify(user.password_hash if user else _UNUSED_HASH, password)
    except (VerificationError, InvalidHashError):
        return None
    return user


def create_token(user_id: int, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    claims = {"sub": str(user_id), "iss": ISSUER, "iat": now, "exp": now + token_lifetime()}
    return jwt.encode(claims, jwt_secret(), algorithm=ALGORITHM)


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_session)],
) -> models.User:
    if token is None:
        raise errors.Unauthenticated("Sign in to continue.")
    try:
        claims = jwt.decode(
            token,
            jwt_secret(),
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": ["sub", "iss", "iat", "exp"]},
        )
        user = db.get(models.User, int(claims["sub"]))
    except jwt.ExpiredSignatureError as exc:
        raise errors.Unauthenticated("Your session has expired. Sign in again.") from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise errors.Unauthenticated("The access token is not valid.") from exc
    if user is None:
        raise errors.Unauthenticated("The access token is not valid.")
    return user


CurrentUser = Annotated[models.User, Depends(get_current_user)]


def require_agent(user: CurrentUser) -> models.User:
    if user.role != "agent":
        raise errors.Forbidden("Only agents can do this.")
    return user


def can_access(user: models.User, ticket: models.Ticket) -> bool:
    """Agents work on all tickets, employees only on their own. Anything else is refused."""
    if user.role == "agent":
        return True
    return user.role == "employee" and ticket.requester_id == user.id


def visible_to(query: Select, user: models.User) -> Select:
    """Limits a ticket query to what the user may see, with the same rule as can_access.
    Moved here from main.py on Day 15 so the agent tools use the same rule as the REST API."""
    if user.role == "agent":
        return query
    if user.role == "employee":
        return query.where(models.Ticket.requester_id == user.id)
    return query.where(false())
