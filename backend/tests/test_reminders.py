import base64
import json
import os
import secrets
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import MedicationReminder, PushSubscription
from app.schemas.sensitive import PushTarget
from app.security.crypto import Keyring
from app.services import push, reminders
from test_api import api, client, registration, user

BERLIN = ZoneInfo("Europe/Berlin")
ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"


def b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def browser_keys() -> dict:
    point = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return {"p256dh": b64(point), "auth": b64(os.urandom(16))}


class Recorder:
    def __init__(self, error: type[Exception] | None = None):
        self.error = error
        self.sent: list[tuple[str, str]] = []

    def send(self, target, payload) -> None:
        if self.error:
            raise self.error
        self.sent.append((target.endpoint, payload))


def add_medication(http, engine, name="Metformin", times=("08:00",), **extra):
    body = {"details": {"name": name, "dose": "500 mg"}, "reminder_times": list(times),
            "starts_on": "2026-01-01"} | extra
    assert http.post("/medications", json=body).status_code == 201
    with engine.begin() as connection:
        connection.execute(text("UPDATE medications SET created_at = '2026-01-01'"))


def subscribe(http, endpoint=ENDPOINT):
    return http.put("/push/subscription", json={"endpoint": endpoint, "expirationTime": None,
                                                "keys": browser_keys()})


def run(engine, pusher, local: datetime) -> int:
    keyring = Keyring.from_json(get_settings().secret("kek_keyring"))
    now = local.replace(tzinfo=BERLIN).astimezone(UTC)
    reminders.plan_all(engine, now)
    return reminders.notify_due(engine, keyring, pusher, now)


def due_times(engine) -> list[datetime]:
    with Session(engine) as session:
        return session.scalars(select(MedicationReminder.due_at).order_by(MedicationReminder.due_at)).all()


@pytest.mark.parametrize(("day", "utc_hour"), [(date(2026, 1, 15), 7), (date(2026, 7, 15), 6)])
def test_local_time_stays_the_same_across_daylight_saving(engine, user, day, utc_hour):
    add_medication(user, engine)
    run(engine, Recorder(), datetime.combine(day, datetime.min.time().replace(hour=9)))
    assert due_times(engine)[-1].astimezone(UTC) == datetime(day.year, day.month, day.day, utc_hour, tzinfo=UTC)


@pytest.mark.parametrize("day", [date(2026, 3, 29), date(2026, 10, 25)])
def test_clock_change_day_yields_exactly_one_dose(engine, user, day):
    add_medication(user, engine, times=("02:30",))
    for hour in (4, 4, 23):
        run(engine, Recorder(), datetime(day.year, day.month, day.day, hour))
    local_days = [moment.astimezone(BERLIN).date() for moment in due_times(engine)]
    assert local_days.count(day) == 1


def test_one_private_notification_for_all_doses_due_together(engine, user):
    add_medication(user, engine, "Metformin")
    add_medication(user, engine, "Ramipril")
    subscribe(user)
    pusher = Recorder()
    run(engine, pusher, datetime(2026, 5, 4, 7, 59))
    assert pusher.sent == []
    run(engine, pusher, datetime(2026, 5, 4, 8, 0))
    run(engine, pusher, datetime(2026, 5, 4, 8, 1))
    assert len(pusher.sent) == 1
    payload = pusher.sent[0][1]
    assert "Metformin" not in payload and json.loads(payload)["title"] == "İlaç zamanı"


def test_old_doses_are_not_announced_late(engine, user):
    add_medication(user, engine)
    subscribe(user)
    pusher = Recorder()
    run(engine, pusher, datetime(2026, 5, 4, 9, 30))
    assert pusher.sent == []


def test_failed_push_is_retried_and_dead_subscription_removed(engine, user):
    add_medication(user, engine)
    subscribe(user)
    assert run(engine, Recorder(ConnectionError), datetime(2026, 5, 4, 8, 0)) == 0
    working = Recorder()
    assert run(engine, working, datetime(2026, 5, 4, 8, 1)) == 1 and len(working.sent) == 1
    run(engine, Recorder(push.SubscriptionGone), datetime(2026, 5, 5, 8, 0))
    with Session(engine) as session:
        assert session.scalars(select(PushSubscription)).all() == []


def test_withdrawn_consent_stops_reminders(engine, user):
    add_medication(user, engine)
    subscribe(user)
    user.delete("/me/consent")
    pusher = Recorder()
    run(engine, pusher, datetime(2026, 5, 4, 8, 0))
    assert pusher.sent == [] and due_times(engine) == []


def test_today_list_and_confirmation_are_private(engine, user):
    add_medication(user, engine, times=("00:00", "23:59"))
    today = user.get("/reminders/today").json()
    assert [item["name"] for item in today] == ["Metformin", "Metformin"]
    first = today[0]["id"]
    with client() as other:
        other.post("/auth/register", json=registration("other@example.de"))
        assert other.post(f"/reminders/{first}", json={"status": "taken"}).status_code == 404
    assert user.post(f"/reminders/{first}", json={"status": "taken"}).status_code == 204
    assert user.get("/reminders/today").json()[0]["state"] == "taken"
    exported = user.get("/me/export").json()["medication_reminders"]
    assert {item["id"]: item["status"] for item in exported}[first] == "taken"


def test_a_shared_device_only_notifies_the_latest_user(engine, user):
    subscribe(user)
    with client() as other:
        other.post("/auth/register", json=registration("other@example.de"))
        assert subscribe(other).status_code == 204
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM push_subscriptions")).scalar_one() == 1
        blob = connection.execute(text("SELECT subscription_enc FROM push_subscriptions")).scalar_one()
    assert b"fcm.googleapis.com" not in blob


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/x",
        "https://localhost/x",
        "https://db:5432/x",
        "https://169.254.169.254/latest",
        "https://fcm.googleapis.com.evil.example/x",
        "https://evil.example\\@fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8443/x",
    ],
)
def test_subscription_cannot_point_the_server_elsewhere(user, endpoint):
    assert subscribe(user, endpoint).status_code == 422


class FakeHttp(requests.Session):
    def __init__(self, status: int):
        super().__init__()
        self.status = status
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        response = requests.Response()
        response.status_code = self.status
        response._content = b""
        return response


def test_real_web_push_library_encrypts_and_signs():
    scalar = secrets.randbelow(2**255) + 1
    private = b64(scalar.to_bytes(32, "big"))
    target = PushTarget(endpoint=ENDPOINT, keys=browser_keys())
    http = FakeHttp(201)
    push.WebPusher(private, "mailto:test@example.com", http).send(target, "secret payload")
    url, sent = http.calls[0]
    assert url == ENDPOINT and b"secret payload" not in sent["data"]
    assert push.public_key(private) in sent["headers"]["authorization"]
    with pytest.raises(push.SubscriptionGone):
        push.WebPusher(private, "mailto:test@example.com", FakeHttp(410)).send(target, "x")
