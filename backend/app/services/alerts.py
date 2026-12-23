import logging
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import AlertDelivery, AuditEvent, EmergencyAlert, EmergencyContact, HealthLog, User
from app.schemas.sensitive import (
    AlertPayload,
    BloodGlucose,
    BloodPressure,
    ContactDetails,
    Measurement,
    Profile,
    ReportReading,
)
from app.security.crypto import Keyring
from app.services import alert_templates, records
from app.services.notifier import Notifier, Recipient
from app.services.vault import UserVault

QUEUE = "alerts"
MAX_ATTEMPTS = 8
RETRY_AFTER = timedelta(seconds=10)
RETRY_AT_MOST = timedelta(minutes=5)
EXPIRES_AFTER = timedelta(minutes=30)
DEDUPLICATE_WITHIN = {
    "manual": timedelta(minutes=5),
    "critical_pressure": timedelta(minutes=15),
    "critical_glucose": timedelta(minutes=15),
}
LATEST_WITHIN = timedelta(hours=24)

log = logging.getLogger("alerts")


class NoContacts(Exception):
    pass


def critical_kind(measurement: Measurement, settings: Settings) -> str | None:
    if isinstance(measurement, BloodPressure):
        if not settings.critical_systolic_low <= measurement.systolic <= settings.critical_systolic_high:
            return "critical_pressure"
    if isinstance(measurement, BloodGlucose):
        if not settings.critical_glucose_low <= measurement.mg_dl <= settings.critical_glucose_high:
            return "critical_glucose"
    return None


def latest_readings(session: Session, vault: UserVault) -> list[ReportReading]:
    rows = session.scalars(
        select(HealthLog)
        .where(HealthLog.user_id == vault.user_id, HealthLog.recorded_at > func.now() - LATEST_WITHIN)
        .order_by(HealthLog.recorded_at.desc())
        .limit(20)
    )
    found: dict[str, ReportReading] = {}
    for row in rows:
        item = vault.unseal(row.payload_enc, Measurement, HealthLog.__tablename__, row.id)
        if item.kind != "symptom":
            found.setdefault(item.kind, ReportReading(recorded_at=row.recorded_at, measurement=item))
    return list(found.values())


def raise_alert(
    session: Session,
    vault: UserVault,
    kind: str = "manual",
    payload: AlertPayload | None = None,
    notify: bool = True,
) -> tuple[EmergencyAlert, bool]:
    user_id = vault.user_id
    session.execute(select(User.id).where(User.id == user_id).with_for_update())
    if window := DEDUPLICATE_WITHIN.get(kind):
        recent = session.scalar(
            select(EmergencyAlert)
            .where(
                EmergencyAlert.user_id == user_id,
                EmergencyAlert.kind == kind,
                EmergencyAlert.created_at > func.now() - window,
                EmergencyAlert.id.in_(select(AlertDelivery.alert_id).where(AlertDelivery.status != "failed")),
            )
            .order_by(EmergencyAlert.created_at.desc())
            .limit(1)
        )
        if recent:
            return recent, False
    shares = records.may_share(session, user_id)
    contacts = session.scalars(
        select(EmergencyContact.id)
        .where(EmergencyContact.user_id == user_id)
        .order_by(EmergencyContact.priority)
    ).all()
    if kind == "manual":
        if not contacts:
            raise NoContacts
    elif not (notify and shares):
        contacts = []
    alert = EmergencyAlert(id=uuid.uuid4(), user_id=user_id, kind=kind)
    if shares:
        if payload is None:
            payload = AlertPayload(readings=latest_readings(session, vault))
        alert.payload_enc = vault.seal(payload, EmergencyAlert.__tablename__, alert.id)
    session.add(alert)
    session.flush()
    session.add_all(AlertDelivery(user_id=user_id, alert_id=alert.id, contact_id=c) for c in contacts)
    session.add(AuditEvent(subject_id=user_id, action=f"alert.{kind}"))
    session.flush()
    return alert, True


def _deliver(session: Session, keyring: Keyring, notifier: Notifier, delivery: AlertDelivery) -> str:
    vault = UserVault.open(session, keyring, delivery.user_id)
    alert = session.get_one(EmergencyAlert, delivery.alert_id)
    shares = records.may_share(session, delivery.user_id)
    if alert.kind != "manual" and not shares:
        return "failed"
    payload = AlertPayload()
    if shares and alert.payload_enc:
        payload = vault.unseal(alert.payload_enc, AlertPayload, EmergencyAlert.__tablename__, alert.id)
    contact = session.get_one(EmergencyContact, delivery.contact_id)
    details = vault.unseal(contact.details_enc, ContactDetails, EmergencyContact.__tablename__, contact.id)
    user = session.get_one(User, delivery.user_id)
    profile = vault.unseal(user.profile_enc, Profile, User.__tablename__, user.id)
    message = alert_templates.render(
        alert.kind, user.language, profile.full_name, payload, ZoneInfo(user.timezone)
    )
    recipient = Recipient(details.phone, details.email, details.telegram_chat_id)
    return notifier.send(recipient, message)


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
        delivery.status = _deliver(session, keyring, notifier, delivery)
    except Exception as error:
        log.error("delivery %s failed: %s", delivery.id, type(error).__name__)
        if delivery.attempts >= MAX_ATTEMPTS:
            delivery.status = "failed"
        else:
            delay = min(RETRY_AFTER * 2 ** (delivery.attempts - 1), RETRY_AT_MOST)
            delivery.next_attempt_at = datetime.now(UTC) + delay
    return True


def process_due(engine: Engine, keyring: Keyring, notifier: Notifier) -> int:
    processed = 0
    while True:
        with Session(engine) as session, session.begin():
            if not _process_one(session, keyring, notifier):
                return processed
        processed += 1
