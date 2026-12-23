import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response
from pydantic import BaseModel
from redis import Redis, RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Db, RedisClient, Vault
from app.models import AlertDelivery, EmergencyAlert, EmergencyContact
from app.schemas.sensitive import ContactDetails
from app.services import alerts
from app.services.vault import UserVault

router = APIRouter(prefix="/alerts", tags=["emergency"])


class DeliveryOut(BaseModel):
    name: str
    phone: str
    status: Literal["pending", "sent", "simulated", "failed"]


class AlertOut(BaseModel):
    id: uuid.UUID
    kind: str
    shared: bool
    created_at: datetime
    deliveries: list[DeliveryOut]


def _out(db: Session, vault: UserVault, alert: EmergencyAlert) -> AlertOut:
    rows = db.execute(
        select(AlertDelivery, EmergencyContact)
        .join(EmergencyContact, EmergencyContact.id == AlertDelivery.contact_id)
        .where(AlertDelivery.alert_id == alert.id)
        .order_by(EmergencyContact.priority, EmergencyContact.id)
    )
    deliveries = []
    for delivery, contact in rows:
        details = vault.unseal(
            contact.details_enc, ContactDetails, EmergencyContact.__tablename__, contact.id
        )
        deliveries.append(DeliveryOut(name=details.name, phone=details.phone, status=delivery.status))
    return AlertOut(
        id=alert.id,
        kind=alert.kind,
        shared=alert.payload_enc is not None,
        created_at=alert.created_at,
        deliveries=deliveries,
    )


def wake_worker(redis: Redis, alert_id: uuid.UUID) -> None:
    try:
        redis.lpush(alerts.QUEUE, str(alert_id))
    except RedisError:
        pass


@router.post("", status_code=201)
def raise_alert(
    response: Response, tasks: BackgroundTasks, db: Db, vault: Vault, redis: RedisClient
) -> AlertOut:
    try:
        alert, created = alerts.raise_alert(db, vault)
    except alerts.NoContacts:
        raise HTTPException(409, "there are no emergency contacts") from None
    if created:
        tasks.add_task(wake_worker, redis, alert.id)
    else:
        response.status_code = 200
    return _out(db, vault, alert)


@router.get("/{alert_id}")
def show(alert_id: uuid.UUID, db: Db, vault: Vault) -> AlertOut:
    alert = db.scalar(
        select(EmergencyAlert).where(EmergencyAlert.id == alert_id, EmergencyAlert.user_id == vault.user_id)
    )
    if alert is None:
        raise HTTPException(404, "not found")
    return _out(db, vault, alert)
