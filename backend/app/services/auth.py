import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from redis import Redis
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import AuditEvent, AuthSession, Credential, User
from app.security.crypto import blind_index

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(32))


class InvalidCredentials(Exception):
    pass


class TooManyAttempts(Exception):
    pass


def set_password(session: Session, user_id: uuid.UUID, password: str) -> None:
    session.add(Credential(user_id=user_id, password_hash=hasher.hash(password)))


def verify_password(session: Session, user_id: uuid.UUID | None, password: str) -> bool:
    credential = session.get(Credential, user_id) if user_id else None
    try:
        hasher.verify(credential.password_hash if credential else DUMMY_HASH, password)
    except (VerifyMismatchError, InvalidHashError):
        return False
    if credential is None:
        return False
    if hasher.check_needs_rehash(credential.password_hash):
        credential.password_hash = hasher.hash(password)
    return True


def _count_attempt(redis: Redis, key: str, limit: int, window: int) -> None:
    with redis.pipeline() as pipe:
        pipe.set(key, 0, ex=window, nx=True)
        pipe.incr(key)
        attempts = pipe.execute()[1]
    if attempts > limit:
        raise TooManyAttempts


def authenticate(
    session: Session,
    redis: Redis,
    index_key: str,
    email: str,
    password: str,
    limit: int,
    window: int,
) -> uuid.UUID:
    index = blind_index(email, index_key)
    key = f"login:{index.hex()}"
    _count_attempt(redis, key, limit, window)
    user_id = session.scalar(select(User.id).where(User.email_index == index))
    if not verify_password(session, user_id, password):
        raise InvalidCredentials
    redis.delete(key)
    session.add(AuditEvent(subject_id=user_id, action="auth.login"))
    return user_id


def _token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def create_session(session: Session, user_id: uuid.UUID, days: int) -> str:
    token = secrets.token_urlsafe(32)
    session.execute(delete(AuthSession).where(AuthSession.user_id == user_id, AuthSession.expires_at <= func.now()))
    expires_at = datetime.now(UTC) + timedelta(days=days)
    session.add(AuthSession(user_id=user_id, token_hash=_token_hash(token), expires_at=expires_at))
    return token


def resolve_session(session: Session, token: str) -> uuid.UUID | None:
    return session.scalar(
        select(AuthSession.user_id).where(
            AuthSession.token_hash == _token_hash(token), AuthSession.expires_at > func.now()
        )
    )


def revoke_session(session: Session, token: str) -> None:
    session.execute(delete(AuthSession).where(AuthSession.token_hash == _token_hash(token)))
