import json
import uuid
from datetime import date, datetime, time, timedelta, UTC
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, exists, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Consent, Medication, MedicationReminder, User
from app.security.crypto import Keyring
from app.services import push, records
from app.services.vault import UserVault

NOTIFY_WINDOW = timedelta(minutes=60)
MISSED_AFTER = timedelta(hours=4)
PAYLOADS = {
    "de": {"title": "Zeit für Ihre Medikamente", "body": "Bitte öffnen Sie die App."},
    "tr": {"title": "İlaç zamanı", "body": "Lütfen uygulamayı açın."},
    "en": {"title": "Time for your medication", "body": "Please open the app."},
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


def _due(now: datetime):
    return (
        MedicationReminder.status == "pending",
        MedicationReminder.processed_at.is_(None),
        MedicationReminder.due_at <= now,
        MedicationReminder.due_at > now - NOTIFY_WINDOW,
    )


def notify_due(engine: Engine, keyring: Keyring, pusher: push.Pusher, now: datetime) -> int:
    with Session(engine) as session:
        user_ids = session.scalars(
            select(User.id)
            .where(
                _consenting(),
                exists().where(MedicationReminder.user_id == User.id, *_due(now)),
            )
        ).all()
    notified = 0
    for user_id in user_ids:
        with Session(engine) as session, session.begin():
            ids = session.scalars(
                select(MedicationReminder.id)
                .where(MedicationReminder.user_id == user_id, *_due(now))
                .with_for_update(skip_locked=True)
            ).all()
            if not ids:
                continue
            user = session.get_one(User, user_id)
            vault = UserVault.open(session, keyring, user_id)
            if not push.broadcast(session, vault, pusher, json.dumps(PAYLOADS[user.language])):
                continue
            session.execute(
                update(MedicationReminder).where(MedicationReminder.id.in_(ids)).values(processed_at=now)
            )
            notified += 1
    return notified


def state(reminder: MedicationReminder, now: datetime) -> str:
    if reminder.status != "pending":
        return reminder.status
    if reminder.due_at > now:
        return "upcoming"
    return "missed" if now - reminder.due_at > MISSED_AFTER else "due"
