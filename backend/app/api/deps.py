import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request
from redis import Redis
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_engine
from app.services import auth
from app.services.vault import UserVault

SESSION_COOKIE = "session"


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session, session.begin():
        yield session


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


Db = Annotated[Session, Depends(get_session, scope="function")]
Config = Annotated[Settings, Depends(get_settings)]
RedisClient = Annotated[Redis, Depends(get_redis)]
SessionToken = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


def current_user_id(db: Db, token: SessionToken = None) -> uuid.UUID:
    user_id = auth.resolve_session(db, token) if token else None
    if user_id is None:
        raise HTTPException(401, "authentication required")
    return user_id


CurrentUser = Annotated[uuid.UUID, Depends(current_user_id)]


def current_vault(request: Request, db: Db, user_id: CurrentUser) -> UserVault:
    return UserVault.open(db, request.app.state.keyring, user_id)


Vault = Annotated[UserVault, Depends(current_vault)]
