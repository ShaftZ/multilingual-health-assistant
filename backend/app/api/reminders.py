import uuid
from datetime import UTC, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import Config, CurrentUser, Db, Vault
from app.models import AuditEvent, Medication, MedicationReminder, User
from app.schemas.api import Input
from app.schemas.sensitive import MedicationDetails, PushTarget
from app.services import push, records, reminders

router = APIRouter(tags=["reminders"])


class ReminderOut(BaseModel):
    id: uuid.UUID
    due_at: datetime
    name: str
    dose: str
    state: Literal["upcoming", "due", "missed", "taken", "skipped"]


class ReminderAction(Input):
    status: Literal["taken", "skipped"]


class Unsubscribe(Input):
    endpoint: str


@router.get("/reminders/today")
def today(db: Db, vault: Vault) -> list[ReminderOut]:
    records.require_consent(db, vault.user_id)
    now = datetime.now(UTC)
    user = db.get_one(User, vault.user_id)
    zone = ZoneInfo(user.timezone)
    day = now.astimezone(zone).date()
    reminders.plan_day(db, user, day)
    start, end = reminders.day_bounds(day, zone)
    rows = db.execute(
        select(MedicationReminder, Medication)
        .join(Medication, Medication.id == MedicationReminder.medication_id)
        .where(
            MedicationReminder.user_id == user.id,
            MedicationReminder.due_at >= start,
            MedicationReminder.due_at < end,
        )
        .order_by(MedicationReminder.due_at, Medication.id)
    )
    result = []
    for reminder, medication in rows:
        details = vault.unseal(
            medication.details_enc, MedicationDetails, Medication.__tablename__, medication.id
        )
        result.append(
            ReminderOut(
                id=reminder.id,
                due_at=reminder.due_at,
                name=details.name,
                dose=details.dose,
                state=reminders.state(reminder, now),
            )
        )
    return result


@router.post("/reminders/{reminder_id}", status_code=204)
def act(reminder_id: uuid.UUID, data: ReminderAction, db: Db, user_id: CurrentUser) -> None:
    records.require_consent(db, user_id)
    reminder = db.scalar(
        select(MedicationReminder).where(
            MedicationReminder.id == reminder_id, MedicationReminder.user_id == user_id
        )
    )
    if reminder is None:
        raise HTTPException(404, "not found")
    reminder.status = data.status
    reminder.acted_at = datetime.now(UTC)
    db.add(AuditEvent(subject_id=user_id, action=f"reminder.{data.status}"))


@router.get("/push/key")
def key(user_id: CurrentUser, config: Config) -> dict:
    try:
        private_key = config.secret("vapid_private_key")
    except FileNotFoundError:
        raise HTTPException(503, "notifications are not configured") from None
    return {"key": push.public_key(private_key)}


@router.put("/push/subscription", status_code=204)
def subscribe(target: PushTarget, db: Db, vault: Vault) -> None:
    if not push.is_push_service(target.endpoint):
        raise HTTPException(422, "unknown push service")
    records.require_consent(db, vault.user_id)
    push.subscribe(db, vault, target)


@router.post("/push/unsubscribe", status_code=204)
def unsubscribe(data: Unsubscribe, db: Db, user_id: CurrentUser) -> None:
    push.unsubscribe(db, data.endpoint, user_id)
