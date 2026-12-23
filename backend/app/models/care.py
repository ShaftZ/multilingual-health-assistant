import uuid
from datetime import date, datetime, time

from sqlalchemy import CheckConstraint, ForeignKey, Index, LargeBinary, SmallInteger, Time
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import UserOwned


class Medication(UserOwned):
    __tablename__ = "medications"

    details_enc: Mapped[bytes] = mapped_column(LargeBinary)
    reminder_times: Mapped[list[time]] = mapped_column(ARRAY(Time))
    starts_on: Mapped[date]
    ends_on: Mapped[date | None]
    is_active: Mapped[bool] = mapped_column(default=True)


class HealthLog(UserOwned):
    __tablename__ = "health_logs"
    __table_args__ = (Index("ix_health_logs_user_id_recorded_at", "user_id", "recorded_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    recorded_at: Mapped[datetime]
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)


class EmergencyContact(UserOwned):
    __tablename__ = "emergency_contacts"
    __table_args__ = (CheckConstraint("priority BETWEEN 1 AND 10", name="priority"),)

    details_enc: Mapped[bytes] = mapped_column(LargeBinary)
    priority: Mapped[int] = mapped_column(SmallInteger, default=1)


class MedicalReport(UserOwned):
    __tablename__ = "medical_reports"
    __table_args__ = (CheckConstraint("period_end >= period_start", name="period"),)

    period_start: Mapped[date]
    period_end: Mapped[date]
    content_enc: Mapped[bytes] = mapped_column(LargeBinary)
