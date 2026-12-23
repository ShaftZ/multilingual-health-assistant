import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import HealthLog, MedicalReport, Medication, User
from app.schemas.sensitive import (
    BloodGlucose,
    BloodPressure,
    GlucoseSummary,
    Measurement,
    MedicationDetails,
    PressureSummary,
    Profile,
    ReportContent,
    ReportMedication,
    ReportReading,
    Spread,
)
from app.services import records
from app.services.vault import UserVault

MAX_READINGS = 2000


class TooManyReadings(Exception):
    pass


def _spread(values: list[int]) -> Spread:
    average = int(sum(values) / len(values) + 0.5)
    return Spread(average=average, minimum=min(values), maximum=max(values))


def _pressure(readings: list[BloodPressure]) -> PressureSummary | None:
    if not readings:
        return None
    pulses = [item.pulse for item in readings if item.pulse is not None]
    return PressureSummary(
        count=len(readings),
        systolic=_spread([item.systolic for item in readings]),
        diastolic=_spread([item.diastolic for item in readings]),
        pulse=_spread(pulses) if pulses else None,
    )


def _glucose(readings: list[BloodGlucose]) -> GlucoseSummary | None:
    if not readings:
        return None
    return GlucoseSummary(count=len(readings), mg_dl=_spread([item.mg_dl for item in readings]))


def _readings(session: Session, vault: UserVault, start: datetime, end: datetime) -> list[ReportReading]:
    rows = session.scalars(
        select(HealthLog)
        .where(HealthLog.user_id == vault.user_id, HealthLog.recorded_at >= start, HealthLog.recorded_at < end)
        .order_by(HealthLog.recorded_at, HealthLog.id)
        .limit(MAX_READINGS + 1)
    ).all()
    if len(rows) > MAX_READINGS:
        raise TooManyReadings
    return [
        ReportReading(
            recorded_at=row.recorded_at,
            measurement=vault.unseal(row.payload_enc, Measurement, HealthLog.__tablename__, row.id),
        )
        for row in rows
    ]


def _medications(session: Session, vault: UserVault, first: date, last: date) -> list[ReportMedication]:
    rows = session.scalars(
        select(Medication)
        .where(
            Medication.user_id == vault.user_id,
            Medication.starts_on <= last,
            or_(Medication.ends_on.is_(None), Medication.ends_on >= first),
        )
        .order_by(Medication.starts_on, Medication.id)
    )
    return [
        ReportMedication(
            **vault.unseal(row.details_enc, MedicationDetails, Medication.__tablename__, row.id).model_dump(),
            reminder_times=row.reminder_times,
            starts_on=row.starts_on,
            ends_on=row.ends_on,
        )
        for row in rows
    ]


def create_report(
    session: Session, vault: UserVault, first: date, last: date, language: str
) -> tuple[MedicalReport, ReportContent]:
    records.require_consent(session, vault.user_id)
    user = session.get_one(User, vault.user_id)
    profile = vault.unseal(user.profile_enc, Profile, User.__tablename__, user.id)
    zone = ZoneInfo(user.timezone)
    start = datetime.combine(first, time.min, zone)
    end = datetime.combine(last + timedelta(days=1), time.min, zone)
    readings = _readings(session, vault, start, end)
    measurements = [item.measurement for item in readings]
    glucose = [item for item in measurements if isinstance(item, BloodGlucose)]
    content = ReportContent(
        language=language,
        patient_language=user.language,
        timezone=user.timezone,
        generated_at=datetime.now(UTC),
        patient_name=profile.full_name,
        birth_date=profile.birth_date,
        pressure=_pressure([item for item in measurements if isinstance(item, BloodPressure)]),
        glucose_fasting=_glucose([item for item in glucose if item.fasting]),
        glucose_other=_glucose([item for item in glucose if not item.fasting]),
        medications=_medications(session, vault, first, last),
        readings=readings,
    )
    row = MedicalReport(id=uuid.uuid4(), user_id=vault.user_id, period_start=first, period_end=last)
    row.content_enc = vault.seal(content, MedicalReport.__tablename__, row.id)
    session.add(row)
    session.flush()
    return row, content
