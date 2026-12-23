from datetime import timedelta

import pytest
from fakeredis import FakeRedis, FakeServer
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_redis
from app.core.config import get_settings
from app.main import app
from app.models import AlertDelivery
from app.security.crypto import Keyring
from app.services import alerts, nlu
from app.services.notifier import NotifierSettings, build
from test_api import api, client, registration, user


class Recorder:
    def __init__(self, failures: int = 0):
        self.failures = failures
        self.messages: list[tuple[str, str]] = []

    def send(self, recipient, message) -> str:
        if self.failures:
            self.failures -= 1
            raise ConnectionError
        self.messages.append((recipient.phone, message.body))
        return "sent"


def add_contact(http, name="Mehmet", phone="+49 30 1234", priority=1):
    body = {"details": {"name": name, "phone": phone, "relation": "oğul"}, "priority": priority}
    return http.post("/emergency-contacts", json=body)


def work(engine, notifier) -> int:
    keyring = Keyring.from_json(get_settings().secret("kek_keyring"))
    return alerts.process_due(engine, keyring, notifier)


def statuses(http, alert_id):
    return [item["status"] for item in http.get(f"/alerts/{alert_id}").json()["deliveries"]]


def retry_now(engine):
    with engine.begin() as connection:
        connection.execute(text("UPDATE alert_deliveries SET next_attempt_at = now()"))


def test_alert_reaches_contacts_in_priority_order_without_health_data(engine, user):
    add_contact(user, "Zeynep", "+49 30 2", 2)
    add_contact(user, "Mehmet", "+49 30 1", 1)
    user.post("/health-logs", json={
        "recorded_at": "2026-12-01T10:00:00Z", "measurement": {"kind": "symptom", "text": "Baş dönmesi"}})
    created = user.post("/alerts")
    assert created.status_code == 201
    assert [d["status"] for d in created.json()["deliveries"]] == ["pending", "pending"]
    notifier = Recorder()
    assert work(engine, notifier) == 2
    assert sorted(phone for phone, _ in notifier.messages) == ["+49 30 1", "+49 30 2"]
    message = notifier.messages[0][1]
    assert "Ayşe Yılmaz" in message and "112" in message and "braucht" in message
    assert "Baş dönmesi" not in message
    assert statuses(user, created.json()["id"]) == ["sent", "sent"]


def test_pressing_twice_sends_once(engine, user):
    add_contact(user)
    first = user.post("/alerts")
    second = user.post("/alerts")
    assert (second.status_code, second.json()["id"]) == (200, first.json()["id"])
    notifier = Recorder()
    work(engine, notifier)
    assert len(notifier.messages) == 1


def test_alert_survives_a_dead_queue(engine, user):
    add_contact(user)
    server = FakeServer()
    server.connected = False
    app.dependency_overrides[get_redis] = lambda: FakeRedis(server=server)
    assert user.post("/alerts").status_code == 201
    assert work(engine, Recorder()) == 1


def test_failures_are_retried_then_reported(engine, user):
    add_contact(user)
    alert_id = user.post("/alerts").json()["id"]
    flaky = Recorder(failures=1)
    work(engine, flaky)
    assert statuses(user, alert_id) == ["pending"]
    retry_now(engine)
    work(engine, flaky)
    assert statuses(user, alert_id) == ["sent"]


def test_permanent_failure_is_visible_and_can_be_raised_again(engine, user):
    add_contact(user)
    alert_id = user.post("/alerts").json()["id"]
    broken = Recorder(failures=10)
    for _ in range(alerts.MAX_ATTEMPTS):
        work(engine, broken)
        retry_now(engine)
    assert statuses(user, alert_id) == ["failed"]
    assert user.post("/alerts").status_code == 201


@pytest.mark.parametrize(("name", "status"), [("", "failed"), ("console", "simulated")])
def test_nothing_claims_to_be_sent_without_a_provider(engine, user, name, status):
    add_contact(user)
    alert_id = user.post("/alerts").json()["id"]
    work(engine, build(NotifierSettings(_env_file=None, notifier_channels=name)))
    assert statuses(user, alert_id) == [status]


def test_stale_alerts_are_not_sent(engine, user):
    add_contact(user)
    alert_id = user.post("/alerts").json()["id"]
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE alert_deliveries SET created_at = now() - :age"), {"age": timedelta(hours=1)}
        )
    notifier = Recorder()
    work(engine, notifier)
    assert notifier.messages == [] and statuses(user, alert_id) == ["failed"]


def test_alert_needs_contacts_and_ownership_but_not_health_consent(engine, user):
    assert user.post("/alerts").status_code == 409
    add_contact(user)
    user.delete("/me/consent")
    alert_id = user.post("/alerts").json()["id"]
    with client() as other:
        other.post("/auth/register", json=registration("other@example.de"))
        assert other.get(f"/alerts/{alert_id}").status_code == 404
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(AlertDelivery)) == 1


def test_contact_needs_a_dialable_phone(user):
    assert add_contact(user, phone="call me").status_code == 422
    assert add_contact(user, phone="javascript:alert(1)").status_code == 422


@pytest.mark.parametrize(
    ("said", "answer"),
    [("Evet", True), ("Evet imdat", True), ("Nefes alamıyorum", True), ("No emergency", False),
     ("Hayır istemiyorum", False), ("Bilmiyorum", None), ("", None)],
)
def test_spoken_answer_to_notify_question(said, answer):
    assert nlu.wants_alert(said) is answer
