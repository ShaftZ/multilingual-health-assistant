import uuid
from datetime import date, datetime, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, Consent, EmergencyContact, HealthLog, Medication, User
from app.schemas.sensitive import BloodGlucose, BloodPressure, ContactDetails, MedicationDetails, Profile, SymptomNote
from app.security.crypto import Keyring, blind_index
from app.services.vault import UserVault

HEALTH_PURPOSE = "health_data_processing"


class ConsentRequired(Exception):
    pass


def register_user(
    session: Session,
    keyring: Keyring,
    index_key: str,
    profile: Profile,
    policy_version: str,
    language: str = "de",
) -> User:
    user_id = uuid.uuid4()
    user = User(id=user_id, email_index=blind_index(profile.email, index_key), language=language)
    vault, key = UserVault.create(keyring, user_id)
    user.profile_enc = vault.seal(profile, User.__tablename__, user_id)
    session.add(user)
    session.flush()
    session.add(key)
    session.add(Consent(user_id=user_id, purpose=HEALTH_PURPOSE, policy_version=policy_version))
    session.add(AuditEvent(subject_id=user_id, action="user.registered"))
    session.flush()
    return user


def find_user_by_email(session: Session, index_key: str, email: str) -> User | None:
    return session.scalar(select(User).where(User.email_index == blind_index(email, index_key)))


def require_consent(session: Session, user_id: uuid.UUID) -> None:
    active = session.scalars(
        select(Consent.id).where(
            Consent.user_id == user_id,
            Consent.purpose == HEALTH_PURPOSE,
            Consent.withdrawn_at.is_(None),
        )
    ).first()
    if active is None:
        raise ConsentRequired


def grant_consent(session: Session, user_id: uuid.UUID, policy_version: str) -> None:
    try:
        require_consent(session, user_id)
    except ConsentRequired:
        session.add(Consent(user_id=user_id, purpose=HEALTH_PURPOSE, policy_version=policy_version))
        session.add(AuditEvent(subject_id=user_id, action="consent.granted"))


def add_health_log(
    session: Session,
    vault: UserVault,
    measurement: BloodPressure | BloodGlucose | SymptomNote,
    recorded_at: datetime,
) -> HealthLog:
    require_consent(session, vault.user_id)
    row = HealthLog(id=uuid.uuid4(), user_id=vault.user_id, recorded_at=recorded_at)
    row.payload_enc = vault.seal(measurement, HealthLog.__tablename__, row.id)
    session.add(row)
    session.flush()
    return row


def add_medication(
    session: Session,
    vault: UserVault,
    details: MedicationDetails,
    reminder_times: list[time],
    starts_on: date,
    ends_on: date | None = None,
) -> Medication:
    require_consent(session, vault.user_id)
    row = Medication(
        id=uuid.uuid4(), user_id=vault.user_id, reminder_times=reminder_times, starts_on=starts_on, ends_on=ends_on
    )
    row.details_enc = vault.seal(details, Medication.__tablename__, row.id)
    session.add(row)
    session.flush()
    return row


def add_emergency_contact(
    session: Session, vault: UserVault, details: ContactDetails, priority: int = 1
) -> EmergencyContact:
    row = EmergencyContact(id=uuid.uuid4(), user_id=vault.user_id, priority=priority)
    row.details_enc = vault.seal(details, EmergencyContact.__tablename__, row.id)
    session.add(row)
    session.flush()
    return row
