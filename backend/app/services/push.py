import base64
import hashlib
import logging
import uuid
from typing import Protocol
from urllib.parse import urlsplit

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException, webpush
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import PushSubscription
from app.schemas.sensitive import PushTarget
from app.services.vault import UserVault

PUSH_HOSTS = (
    "fcm.googleapis.com",
    "push.services.mozilla.com",
    "web.push.apple.com",
    "notify.windows.com",
)
TTL_SECONDS = 3600

log = logging.getLogger("push")


class SubscriptionGone(Exception):
    pass


class Pusher(Protocol):
    def send(self, target: PushTarget, payload: str) -> None: ...


def is_push_service(endpoint: str) -> bool:
    if any(char in endpoint for char in "\\@ \t\r\n"):
        return False
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError:
        return False
    host = parts.hostname or ""
    known = any(host == item or host.endswith(f".{item}") for item in PUSH_HOSTS)
    return parts.scheme == "https" and port in (None, 443) and known


class _NoRedirects(requests.Session):
    def request(self, method, url, **kwargs):
        kwargs["allow_redirects"] = False
        return super().request(method, url, **kwargs)


class WebPusher:
    def __init__(self, private_key: str, subject: str, session: requests.Session | None = None):
        self._private_key = private_key
        self._subject = subject
        self._session = session or _NoRedirects()

    def send(self, target: PushTarget, payload: str) -> None:
        if not is_push_service(target.endpoint):
            raise SubscriptionGone
        try:
            webpush(
                target.model_dump(),
                payload,
                vapid_private_key=self._private_key,
                vapid_claims={"sub": self._subject},
                ttl=TTL_SECONDS,
                timeout=10,
                requests_session=self._session,
            )
        except WebPushException as error:
            if error.response is not None and error.response.status_code in (404, 410):
                raise SubscriptionGone from None
            raise


def public_key(private_key: str) -> str:
    scalar = int.from_bytes(base64.urlsafe_b64decode(private_key + "=="), "big")
    point = (
        ec.derive_private_key(scalar, ec.SECP256R1())
        .public_key()
        .public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    )
    return base64.urlsafe_b64encode(point).rstrip(b"=").decode()


def _endpoint_hash(endpoint: str) -> bytes:
    return hashlib.sha256(endpoint.encode()).digest()


def subscribe(session: Session, vault: UserVault, target: PushTarget) -> None:
    unsubscribe(session, target.endpoint)
    row = PushSubscription(
        id=uuid.uuid4(), user_id=vault.user_id, endpoint_hash=_endpoint_hash(target.endpoint)
    )
    row.subscription_enc = vault.seal(target, PushSubscription.__tablename__, row.id)
    session.add(row)
    session.flush()


def unsubscribe(session: Session, endpoint: str, user_id: uuid.UUID | None = None) -> None:
    statement = delete(PushSubscription).where(PushSubscription.endpoint_hash == _endpoint_hash(endpoint))
    if user_id:
        statement = statement.where(PushSubscription.user_id == user_id)
    session.execute(statement)


def broadcast(session: Session, vault: UserVault, pusher: Pusher, payload: str) -> bool:
    rows = session.scalars(select(PushSubscription).where(PushSubscription.user_id == vault.user_id)).all()
    attempted = delivered = 0
    for row in rows:
        target = vault.unseal(
            row.subscription_enc, PushTarget, PushSubscription.__tablename__, row.id
        )
        try:
            pusher.send(target, payload)
            delivered += 1
            attempted += 1
        except SubscriptionGone:
            session.delete(row)
        except Exception as error:
            attempted += 1
            log.error("push %s failed: %s", row.id, type(error).__name__)
    return delivered > 0 or attempted == 0
