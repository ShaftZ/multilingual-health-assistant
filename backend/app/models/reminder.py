import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, LargeBinary, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import UserOwned


class MedicationReminder(UserOwned):
    __tablename__ = "medication_reminders"
    __table_args__ = (
        UniqueConstraint("medication_id", "due_at", name="uq_medication_reminders_medication_id"),
        CheckConstraint("status IN ('pending', 'taken', 'skipped')", name="status"),
        Index(
            "ix_medication_reminders_unsent",
            "due_at",
            postgresql_where=text("status = 'pending' AND processed_at IS NULL"),
        ),
    )

    medication_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medications.id", ondelete="CASCADE"))
    due_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(16), default="pending")
    processed_at: Mapped[datetime | None]
    second_sent_at: Mapped[datetime | None]
    missed_at: Mapped[datetime | None]
    acted_at: Mapped[datetime | None]


class PushSubscription(UserOwned):
    __tablename__ = "push_subscriptions"

    endpoint_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    subscription_enc: Mapped[bytes] = mapped_column(LargeBinary)
