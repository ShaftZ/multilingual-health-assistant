import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models import AlertDelivery, AuditEvent, Consent, EmergencyAlert, EmergencyContact, HealthLog, MedicalReport, Medication, MedicationReminder, User, UserKey
from app.schemas.sensitive import AlertPayload, ContactDetails, Measurement, MedicationDetails, Profile, ReportContent
from app.security.crypto import Keyring
from app.services.vault import UserVault

ENCRYPTED = (
    (Medication, "details_enc", MedicationDetails),
    (HealthLog, "payload_enc", Measurement),
    (EmergencyContact, "details_enc", ContactDetails),
    (MedicalReport, "content_enc", ReportContent),
)


def _plain_columns(row, encrypted: str = "") -> dict:
    skip = {encrypted, "user_id"}
    return {c.name: getattr(row, c.name) for c in row.__table__.columns if c.name not in skip}


def export_user(session: Session, keyring: Keyring, user_id: uuid.UUID) -> dict:
    vault = UserVault.open(session, keyring, user_id)
    user = session.get_one(User, user_id)
    consents = session.scalars(select(Consent).where(Consent.user_id == user_id))
    result = {
        "profile": vault.unseal(user.profile_enc, Profile, User.__tablename__, user_id).model_dump(),
        "language": user.language,
        "timezone": user.timezone,
        "consents": [_plain_columns(row) for row in consents],
    }
    for model, column, schema in ENCRYPTED:
        rows = session.scalars(select(model).where(model.user_id == user_id))
        result[model.__tablename__] = [
            _plain_columns(row, column)
            | vault.unseal(getattr(row, column), schema, model.__tablename__, row.id).model_dump()
            for row in rows
        ]
    alerts = session.scalars(select(EmergencyAlert).where(EmergencyAlert.user_id == user_id))
    result[EmergencyAlert.__tablename__] = [
        _plain_columns(row, "payload_enc")
        | (
            vault.unseal(row.payload_enc, AlertPayload, EmergencyAlert.__tablename__, row.id).model_dump()
            if row.payload_enc
            else {}
        )
        for row in alerts
    ]
    for model in (AlertDelivery, MedicationReminder):
        rows = session.scalars(select(model).where(model.user_id == user_id))
        result[model.__tablename__] = [_plain_columns(row) for row in rows]
    session.add(AuditEvent(subject_id=user_id, action="user.exported"))
    return result


def withdraw_consent(session: Session, user_id: uuid.UUID, purpose: str) -> None:
    session.execute(
        update(Consent)
        .where(Consent.user_id == user_id, Consent.purpose == purpose, Consent.withdrawn_at.is_(None))
        .values(withdrawn_at=func.now())
    )
    session.add(AuditEvent(subject_id=user_id, action="consent.withdrawn"))


def erase_user(session: Session, user_id: uuid.UUID) -> None:
    session.execute(delete(UserKey).where(UserKey.user_id == user_id))
    session.execute(delete(User).where(User.id == user_id))
    session.add(AuditEvent(subject_id=user_id, action="user.erased"))


def rewrap_keys(session: Session, keyring: Keyring) -> int:
    stale = session.scalars(select(UserKey).where(UserKey.kek_id != keyring.active_id).with_for_update()).all()
    for key in stale:
        dek = keyring.unwrap(key.kek_id, key.wrapped_dek, key.user_id)
        key.kek_id, key.wrapped_dek = keyring.wrap(dek, key.user_id)
    return len(stale)
