import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.models import AlertDelivery, AuditEvent, EmergencyAlert, EmergencyContact, User
from app.schemas.sensitive import ContactDetails, Profile
from app.security.crypto import Keyring
from app.services.vault import UserVault

QUEUE = "alerts"
MAX_ATTEMPTS = 3
RETRY_AFTER = timedelta(seconds=10)
EXPIRES_AFTER = timedelta(minutes=30)
DEDUPLICATE_WITHIN = timedelta(minutes=5)
MESSAGES = {
    "de": "{name} braucht möglicherweise Hilfe. Bitte rufen Sie sofort an. Bei Lebensgefahr: 112.",
    "tr": "{name} yardıma ihtiyaç duyuyor olabilir. Lütfen hemen arayın. Hayati tehlikede: 112.",
    "en": "{name} may need help. Please call them now. If life is at risk: 112.",
}

log = logging.getLogger("alerts")


class NoContacts(Exception):
    pass


class Notifier(Protocol):
    result: str

    def send(self, phone: str, message: str) -> None: ...


class SimulatedNotifier:
    result = "simulated"

    def send(self, phone: str, message: str) -> None:
        log.warning("simulated notification, nothing was sent")


class DisabledNotifier:
    result = "failed"

    def send(self, phone: str, message: str) -> None:
        log.error("no notification provider is configured, nothing was sent")


NOTIFIERS = {"disabled": DisabledNotifier, "simulated": SimulatedNotifier}


def raise_alert(session: Session, user_id: uuid.UUID) -> tuple[EmergencyAlert, bool]:
    session.execute(select(User.id).where(User.id == user_id).with_for_update())
    recent = session.scalar(
        select(EmergencyAlert)
        .where(
            EmergencyAlert.user_id == user_id,
            EmergencyAlert.created_at > func.now() - DEDUPLICATE_WITHIN,
            EmergencyAlert.id.in_(
                select(AlertDelivery.alert_id).where(AlertDelivery.status != "failed")
            ),
        )
        .order_by(EmergencyAlert.created_at.desc())
        .limit(1)
    )
    if recent:
        return recent, False
    contacts = session.scalars(
        select(EmergencyContact.id)
        .where(EmergencyContact.user_id == user_id)
        .order_by(EmergencyContact.priority)
    ).all()
    if not contacts:
        raise NoContacts
    alert = EmergencyAlert(id=uuid.uuid4(), user_id=user_id)
    session.add(alert)
    session.flush()
    session.add_all(AlertDelivery(user_id=user_id, alert_id=alert.id, contact_id=c) for c in contacts)
    session.add(AuditEvent(subject_id=user_id, action="alert.raised"))
    session.flush()
    return alert, True


def _deliver(session: Session, keyring: Keyring, notifier: Notifier, delivery: AlertDelivery) -> None:
    vault = UserVault.open(session, keyring, delivery.user_id)
    contact = session.get_one(EmergencyContact, delivery.contact_id)
    details = vault.unseal(contact.details_enc, ContactDetails, EmergencyContact.__tablename__, contact.id)
    user = session.get_one(User, delivery.user_id)
    profile = vault.unseal(user.profile_enc, Profile, User.__tablename__, user.id)
    message = MESSAGES[user.language].format(name=profile.full_name)
    if user.language != "de":
        message += "\n" + MESSAGES["de"].format(name=profile.full_name)
    notifier.send(details.phone, message)


def _process_one(session: Session, keyring: Keyring, notifier: Notifier) -> bool:
    delivery = session.scalar(
        select(AlertDelivery)
        .where(AlertDelivery.status == "pending", AlertDelivery.next_attempt_at <= func.now())
        .order_by(AlertDelivery.next_attempt_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if delivery is None:
        return False
    delivery.attempts += 1
    if delivery.created_at < datetime.now(UTC) - EXPIRES_AFTER:
        delivery.status = "failed"
        return True
    try:
        _deliver(session, keyring, notifier, delivery)
        delivery.status = notifier.result
    except Exception as error:
        log.error("delivery %s failed: %s", delivery.id, type(error).__name__)
        if delivery.attempts >= MAX_ATTEMPTS:
            delivery.status = "failed"
        else:
            delivery.next_attempt_at = datetime.now(UTC) + RETRY_AFTER
    return True


def process_due(engine: Engine, keyring: Keyring, notifier: Notifier) -> int:
    processed = 0
    while True:
        with Session(engine) as session, session.begin():
            if not _process_one(session, keyring, notifier):
                return processed
        processed += 1
