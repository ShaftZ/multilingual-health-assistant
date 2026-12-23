import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.alerts import wake_worker
from app.api.deps import Config, CurrentUser, Db, RedisClient, Vault
from app.models import AuditEvent, EmergencyContact, HealthLog, Medication
from app.schemas.api import (
    ContactOut,
    HealthLogOut,
    MedicationOut,
    NewContact,
    NewHealthLog,
    NewMedication,
)
from app.schemas.sensitive import AlertPayload, ContactDetails, Measurement, MedicationDetails, ReportReading
from app.services import alerts, records

router = APIRouter(tags=["health data"])
FRESH = timedelta(hours=1)
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


def _audit(db: Session, user_id: uuid.UUID, action: str) -> None:
    db.add(AuditEvent(subject_id=user_id, action=action))


def _delete_owned(db: Session, model, row_id: uuid.UUID, user_id: uuid.UUID) -> None:
    deleted = db.scalar(delete(model).where(model.id == row_id, model.user_id == user_id).returning(model.id))
    if deleted is None:
        raise HTTPException(404, "not found")
    _audit(db, user_id, f"{model.__tablename__}.deleted")


def _log_out(vault: Vault, row: HealthLog) -> HealthLogOut:
    measurement = vault.unseal(row.payload_enc, Measurement, HealthLog.__tablename__, row.id)
    return HealthLogOut(id=row.id, recorded_at=row.recorded_at, measurement=measurement)


def _medication_out(vault: Vault, row: Medication) -> MedicationOut:
    details = vault.unseal(row.details_enc, MedicationDetails, Medication.__tablename__, row.id)
    return MedicationOut(
        id=row.id,
        details=details,
        reminder_times=row.reminder_times,
        starts_on=row.starts_on,
        ends_on=row.ends_on,
    )


def _contact_out(vault: Vault, row: EmergencyContact) -> ContactOut:
    details = vault.unseal(row.details_enc, ContactDetails, EmergencyContact.__tablename__, row.id)
    return ContactOut(id=row.id, details=details, priority=row.priority)


@router.post("/health-logs", status_code=201)
def create_health_log(
    data: NewHealthLog, tasks: BackgroundTasks, db: Db, vault: Vault, redis: RedisClient, config: Config
) -> HealthLogOut:
    row = records.add_health_log(db, vault, data.measurement, data.recorded_at)
    _audit(db, vault.user_id, "health_logs.created")
    result = _log_out(vault, row)
    kind = alerts.critical_kind(data.measurement, config)
    if kind and abs(datetime.now(UTC) - data.recorded_at) <= FRESH:
        reading = ReportReading(recorded_at=data.recorded_at, measurement=data.measurement)
        alert, created = alerts.raise_alert(db, vault, kind, AlertPayload(readings=[reading]))
        result.alert_id = alert.id
        if created:
            tasks.add_task(wake_worker, redis, alert.id)
    return result


@router.get("/health-logs")
def list_health_logs(db: Db, vault: Vault, limit: Limit = 50, offset: Offset = 0) -> list[HealthLogOut]:
    rows = db.scalars(
        select(HealthLog)
        .where(HealthLog.user_id == vault.user_id)
        .order_by(HealthLog.recorded_at.desc(), HealthLog.id)
        .limit(limit)
        .offset(offset)
    )
    _audit(db, vault.user_id, "health_logs.read")
    return [_log_out(vault, row) for row in rows]


@router.delete("/health-logs/{row_id}", status_code=204)
def delete_health_log(row_id: uuid.UUID, db: Db, user_id: CurrentUser) -> None:
    _delete_owned(db, HealthLog, row_id, user_id)


@router.post("/medications", status_code=201)
def create_medication(data: NewMedication, db: Db, vault: Vault) -> MedicationOut:
    row = records.add_medication(db, vault, data.details, data.reminder_times, data.starts_on, data.ends_on)
    _audit(db, vault.user_id, "medications.created")
    return _medication_out(vault, row)


@router.get("/medications")
def list_medications(db: Db, vault: Vault, limit: Limit = 50, offset: Offset = 0) -> list[MedicationOut]:
    rows = db.scalars(
        select(Medication)
        .where(Medication.user_id == vault.user_id)
        .order_by(Medication.created_at, Medication.id)
        .limit(limit)
        .offset(offset)
    )
    _audit(db, vault.user_id, "medications.read")
    return [_medication_out(vault, row) for row in rows]


@router.delete("/medications/{row_id}", status_code=204)
def delete_medication(row_id: uuid.UUID, db: Db, user_id: CurrentUser) -> None:
    _delete_owned(db, Medication, row_id, user_id)


@router.post("/emergency-contacts", status_code=201)
def create_contact(data: NewContact, db: Db, vault: Vault) -> ContactOut:
    row = records.add_emergency_contact(db, vault, data.details, data.priority)
    _audit(db, vault.user_id, "emergency_contacts.created")
    return _contact_out(vault, row)


@router.get("/emergency-contacts")
def list_contacts(db: Db, vault: Vault) -> list[ContactOut]:
    rows = db.scalars(
        select(EmergencyContact)
        .where(EmergencyContact.user_id == vault.user_id)
        .order_by(EmergencyContact.priority, EmergencyContact.id)
    )
    return [_contact_out(vault, row) for row in rows]


@router.delete("/emergency-contacts/{row_id}", status_code=204)
def delete_contact(row_id: uuid.UUID, db: Db, user_id: CurrentUser) -> None:
    _delete_owned(db, EmergencyContact, row_id, user_id)
