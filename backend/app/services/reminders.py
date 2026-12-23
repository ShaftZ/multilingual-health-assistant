import json
import uuid
from datetime import date, datetime, time, timedelta, UTC
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, exists, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Consent, Medication, MedicationReminder, User
from app.schemas.sensitive import AlertPayload
from app.security.crypto import Keyring
from app.services import alerts, push, records
from app.services.vault import UserVault

NOTIFY_WINDOW = timedelta(minutes=60)
SECOND_AFTER = timedelta(minutes=15)
MISSED_AFTER = timedelta(minutes=30)
ESCALATE_WITHIN = timedelta(hours=24)
INFORM_CONTACTS_WITHIN = timedelta(hours=2)
PAYLOADS = {
    "de": {"title": "Zeit für Ihre Medikamente", "body": "Bitte öffnen Sie die App."},
    "tr": {"title": "İlaç zamanı", "body": "Lütfen uygulamayı açın."},
    "en": {"title": "Time for your medication", "body": "Please open the app."},
}
SECOND_PAYLOADS = {
    "de": {"title": "Erinnerung: Medikamente", "body": "Noch nicht bestätigt. Bitte öffnen Sie die App."},
    "tr": {"title": "İkinci hatırlatma", "body": "İlacınızı henüz onaylamadınız. Lütfen uygulamayı açın."},
    "en": {"title": "Second reminder", "body": "Not confirmed yet. Please open the app."},
}


def day_bounds(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, zone)
    end = datetime.combine(day + timedelta(days=1), time.min, zone)
    return start.astimezone(UTC), end.astimezone(UTC)


def plan_day(session: Session, user: User, day: date) -> None:
    zone = ZoneInfo(user.timezone)
    medications = session.scalars(
        select(Medication).where(
            Medication.user_id == user.id,
            Medication.is_active,
            Medication.starts_on <= day,
            or_(Medication.ends_on.is_(None), Medication.ends_on >= day),
        )
    )
    rows = []
    for medication in medications:
        for local_time in medication.reminder_times:
            due_at = datetime.combine(day, local_time, zone).astimezone(UTC)
            if due_at >= medication.created_at:
                rows.append(
                    {
                        "id": uuid.uuid4(),
                        "user_id": user.id,
                        "medication_id": medication.id,
                        "due_at": due_at,
                        "status": "pending",
                    }
                )
    if rows:
        session.execute(
            insert(MedicationReminder)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["medication_id", "due_at"])
        )


def _consenting():
    return exists().where(
        Consent.user_id == User.id,
        Consent.purpose == records.HEALTH_PURPOSE,
        Consent.withdrawn_at.is_(None),
    )


def plan_all(engine: Engine, now: datetime) -> None:
    with Session(engine) as session, session.begin():
        users = session.scalars(
            select(User).where(_consenting(), exists().where(Medication.user_id == User.id))
        )
        for user in users:
            today = now.astimezone(ZoneInfo(user.timezone)).date()
            plan_day(session, user, today - timedelta(days=1))
            plan_day(session, user, today)


def _first(now: datetime):
    return (
        MedicationReminder.status == "pending",
        MedicationReminder.processed_at.is_(None),
        MedicationReminder.due_at <= now,
        MedicationReminder.due_at > now - NOTIFY_WINDOW,
    )


def _second(now: datetime):
    return (
        MedicationReminder.status == "pending",
        MedicationReminder.processed_at <= now - SECOND_AFTER,
        MedicationReminder.second_sent_at.is_(None),
        MedicationReminder.due_at > now - NOTIFY_WINDOW,
    )


def _missed(now: datetime):
    return (
        MedicationReminder.status == "pending",
        MedicationReminder.missed_at.is_(None),
        MedicationReminder.due_at <= now - MISSED_AFTER,
        MedicationReminder.due_at > now - ESCALATE_WITHIN,
        or_(
            MedicationReminder.second_sent_at.is_(None),
            MedicationReminder.second_sent_at <= now - SECOND_AFTER,
        ),
    )


def _users_with(engine: Engine, condition) -> list[uuid.UUID]:
    with Session(engine) as session:
        return session.scalars(
            select(User.id).where(
                _consenting(), exists().where(MedicationReminder.user_id == User.id, *condition)
            )
        ).all()


def _locked(session: Session, user_id: uuid.UUID, condition) -> list[MedicationReminder]:
    return session.scalars(
        select(MedicationReminder)
        .where(MedicationReminder.user_id == user_id, *condition)
        .order_by(MedicationReminder.due_at)
        .with_for_update(skip_locked=True)
    ).all()


def _push_round(engine, keyring, pusher, now, condition, payloads, column: str) -> int:
    notified = 0
    for user_id in _users_with(engine, condition):
        with Session(engine) as session, session.begin():
            rows = _locked(session, user_id, condition)
            if not rows:
                continue
            user = session.get_one(User, user_id)
            vault = UserVault.open(session, keyring, user_id)
            if not push.broadcast(session, vault, pusher, json.dumps(payloads[user.language])):
                continue
            for row in rows:
                setattr(row, column, now)
            notified += 1
    return notified


def notify_due(engine: Engine, keyring: Keyring, pusher: push.Pusher, now: datetime) -> int:
    return _push_round(engine, keyring, pusher, now, _first(now), PAYLOADS, "processed_at")


def notify_again(engine: Engine, keyring: Keyring, pusher: push.Pusher, now: datetime) -> int:
    return _push_round(engine, keyring, pusher, now, _second(now), SECOND_PAYLOADS, "second_sent_at")


def escalate_missed(engine: Engine, keyring: Keyring, now: datetime) -> int:
    raised = 0
    for user_id in _users_with(engine, _missed(now)):
        with Session(engine) as session, session.begin():
            rows = _locked(session, user_id, _missed(now))
            if not rows:
                continue
            vault = UserVault.open(session, keyring, user_id)
            recent = [row.due_at for row in rows if row.due_at > now - INFORM_CONTACTS_WITHIN]
            payload = AlertPayload(missed=sorted(set(recent or [row.due_at for row in rows])))
            alerts.raise_alert(session, vault, "missed_medication", payload, notify=bool(recent))
            for row in rows:
                row.missed_at = now
            raised += 1
    return raised


def state(reminder: MedicationReminder, now: datetime) -> str:
    if reminder.status != "pending":
        return reminder.status
    if reminder.due_at > now:
        return "upcoming"
    return "missed" if reminder.missed_at or now - reminder.due_at > MISSED_AFTER else "due"
