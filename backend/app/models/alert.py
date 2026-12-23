import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, LargeBinary, SmallInteger, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import UserOwned


class EmergencyAlert(UserOwned):
    __tablename__ = "emergency_alerts"

    kind: Mapped[str] = mapped_column(String(24), default="manual", server_default="manual")
    payload_enc: Mapped[bytes | None] = mapped_column(LargeBinary)


class AlertDelivery(UserOwned):
    __tablename__ = "alert_deliveries"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'sent', 'simulated', 'failed')", name="status"),
        Index("ix_alert_deliveries_due", "next_attempt_at", postgresql_where=text("status = 'pending'")),
    )

    alert_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("emergency_alerts.id", ondelete="CASCADE"), index=True
    )
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("emergency_contacts.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(server_default=func.now())
