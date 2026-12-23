import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import requests
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AlertDelivery, EmergencyAlert
from app.security.crypto import Keyring
from app.services import alerts, reminders
from app.services.notifier import (
    ConsoleChannel,
    DeliveryFailed,
    Message,
    Notifier,
    NotifierSettings,
    Recipient,
    TelegramChannel,
    build,
)
from test_api import api, user
from test_reminders import Recorder, add_medication, subscribe

BERLIN = ZoneInfo("Europe/Berlin")


class Inbox:
    def __init__(self):
        self.messages = []

    def send(self, recipient, message) -> str:
        self.messages.append((recipient, message))
        return "sent"


def keyring():
    return Keyring.from_json(get_settings().secret("kek_keyring"))


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 5, 4, hour, minute, tzinfo=BERLIN).astimezone(UTC)


def contact(http, **extra):
    details = {"name": "Mehmet", "phone": "+49 30 1", "relation": "oğul", "email": "mehmet@example.de",
               "telegram_chat_id": "12345"} | extra
    assert http.post("/emergency-contacts", json={"details": details}).status_code == 201


def share(http):
    body = {"accept_health_data_processing": True, "policy_version": "2026-12"}
    assert http.post("/me/sharing", json=body).status_code == 204


def record(http, when=None, **measurement):
    body = {"recorded_at": (when or datetime.now(UTC)).isoformat(), "measurement": measurement}
    response = http.post("/health-logs", json=body)
    assert response.status_code == 201
    return response.json()


def pressure(http, systolic, diastolic=80, when=None):
    return record(http, when, kind="blood_pressure", systolic=systolic, diastolic=diastolic)


def deliver(engine) -> Inbox:
    inbox = Inbox()
    alerts.process_due(engine, keyring(), inbox)
    return inbox


def tick(engine, moment, pusher):
    reminders.plan_all(engine, moment)
    reminders.notify_due(engine, keyring(), pusher, moment)
    reminders.notify_again(engine, keyring(), pusher, moment)
    reminders.escalate_missed(engine, keyring(), moment)


def kinds(engine) -> list[str]:
    with Session(engine) as session:
        return session.scalars(select(EmergencyAlert.kind).order_by(EmergencyAlert.created_at)).all()


@pytest.mark.parametrize(("systolic", "critical"), [(181, True), (180, False), (85, False), (84, True)])
def test_pressure_thresholds(engine, user, systolic, critical):
    result = pressure(user, systolic, 60)
    assert (result["alert_id"] is not None) is critical
    assert kinds(engine) == (["critical_pressure"] if critical else [])


@pytest.mark.parametrize(("mg_dl", "critical"), [(59, True), (60, False), (300, False), (301, True)])
def test_glucose_thresholds(user, mg_dl, critical):
    assert (record(user, kind="blood_glucose", mg_dl=mg_dl)["alert_id"] is not None) is critical


def test_old_entries_do_not_raise_an_alarm(engine, user):
    assert pressure(user, 200, when=datetime.now(UTC) - timedelta(days=1))["alert_id"] is None
    assert kinds(engine) == []


def test_without_permission_no_health_data_leaves(engine, user):
    contact(user)
    result = pressure(user, 200)
    shown = user.get(f"/alerts/{result['alert_id']}").json()
    assert shown["shared"] is False and shown["deliveries"] == []
    assert deliver(engine).messages == []


def test_critical_value_reaches_contact_with_values_and_time(engine, user):
    contact(user)
    share(user)
    pressure(user, 200, 110)
    ((recipient, message),) = deliver(engine).messages
    assert (recipient.email, recipient.telegram_chat_id) == ("mehmet@example.de", "12345")
    assert "200/110" in message.body and "Ayşe Yılmaz" in message.body and "112" in message.body
    assert "200/110" in message.short
    with engine.connect() as connection:
        blob = connection.execute(text("SELECT payload_enc FROM emergency_alerts")).scalar_one()
    assert b"systolic" not in blob and b"blood_pressure" not in blob
    assert user.get("/me/export").json()["emergency_alerts"][0]["readings"][0]["measurement"]["systolic"] == 200


def test_manual_alert_carries_latest_values_only_with_permission(engine, user):
    contact(user)
    pressure(user, 130)
    user.post("/alerts")
    assert "130/80" not in deliver(engine).messages[0][1].body
    share(user)
    with engine.begin() as connection:
        connection.execute(text("UPDATE emergency_alerts SET created_at = now() - interval '1 hour'"))
    user.post("/alerts")
    assert "130/80" in deliver(engine).messages[0][1].body


def test_revoking_permission_stops_a_queued_alarm(engine, user):
    contact(user)
    share(user)
    pressure(user, 200)
    assert user.delete("/me/sharing").status_code == 204
    assert deliver(engine).messages == []


def test_repeated_critical_values_do_not_flood(engine, user):
    contact(user)
    share(user)
    first = pressure(user, 200)
    assert pressure(user, 205)["alert_id"] == first["alert_id"]
    record(user, kind="blood_glucose", mg_dl=40)
    assert kinds(engine) == ["critical_pressure", "critical_glucose"]


def test_dose_escalates_from_reminder_to_missed_alert(engine, user):
    add_medication(user, engine)
    subscribe(user)
    contact(user)
    share(user)
    pusher = Recorder()
    for moment in (at(8), at(8, 10)):
        tick(engine, moment, pusher)
    assert len(pusher.sent) == 1
    tick(engine, at(8, 15), pusher)
    assert len(pusher.sent) == 2 and json.loads(pusher.sent[1][1])["title"] == "İkinci hatırlatma"
    tick(engine, at(8, 29), pusher)
    assert kinds(engine) == []
    tick(engine, at(8, 30), pusher)
    tick(engine, at(8, 45), pusher)
    assert kinds(engine) == ["missed_medication"] and len(pusher.sent) == 2
    ((_, message),) = deliver(engine).messages
    assert "04.05. 08:00" in message.body and "Metformin" not in message.body


@pytest.mark.parametrize("status", ["taken", "skipped"])
def test_an_answer_stops_the_escalation(engine, user, status):
    add_medication(user, engine)
    subscribe(user)
    pusher = Recorder()
    tick(engine, at(8), pusher)
    with engine.begin() as connection:
        connection.execute(text("UPDATE medication_reminders SET status = :status"), {"status": status})
    for moment in (at(8, 15), at(8, 30)):
        tick(engine, moment, pusher)
    assert len(pusher.sent) == 1 and kinds(engine) == []


def test_restart_after_an_outage_records_but_does_not_alarm_family_late(engine, user):
    add_medication(user, engine)
    contact(user)
    share(user)
    pusher = Recorder()
    tick(engine, at(13), pusher)
    assert pusher.sent == [] and kinds(engine) == ["missed_medication"]
    assert deliver(engine).messages == []


def test_queued_message_survives_until_a_worker_returns(engine, user):
    contact(user)
    share(user)
    pressure(user, 200)
    with Session(engine) as session:
        assert session.scalars(select(AlertDelivery.status)).all() == ["pending"]
    assert len(deliver(engine).messages) == 1


def test_retries_back_off_far_enough_to_outlast_a_short_outage(engine, user):
    class Down:
        def send(self, recipient, message):
            raise ConnectionError

    contact(user)
    user.post("/alerts")
    waits = []
    for _ in range(alerts.MAX_ATTEMPTS - 1):
        before = datetime.now(UTC)
        alerts.process_due(engine, keyring(), Down())
        with engine.begin() as connection:
            due = connection.execute(text("SELECT next_attempt_at FROM alert_deliveries")).scalar_one()
            connection.execute(text("UPDATE alert_deliveries SET next_attempt_at = now()"))
        waits.append(round((due - before).total_seconds()))
    assert waits == sorted(waits) and timedelta(minutes=10).total_seconds() < sum(waits)
    assert sum(waits) < alerts.EXPIRES_AFTER.total_seconds()


class FakeHttp(requests.Session):
    def __init__(self, status=200, error=False):
        super().__init__()
        self.status, self.error, self.calls = status, error, []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise requests.ConnectionError(url)
        response = requests.Response()
        response.status_code = self.status
        return response


MESSAGE = Message("s", "body", "short")
PERSON = Recipient("+49", "", "12345")


def test_telegram_adapter():
    http = FakeHttp()
    assert Notifier([TelegramChannel("SECRET", http)]).send(PERSON, MESSAGE) == "sent"
    url, sent = http.calls[0]
    assert url.endswith("/botSECRET/sendMessage") and sent["json"] == {"chat_id": "12345", "text": "body"}


@pytest.mark.parametrize("http", [FakeHttp(403), FakeHttp(error=True)])
def test_a_failed_channel_is_retried_and_never_logs_the_token(http, caplog):
    with pytest.raises(DeliveryFailed):
        Notifier([TelegramChannel("SECRET", http)]).send(PERSON, MESSAGE)
    assert "SECRET" not in caplog.text


def test_one_working_channel_is_enough_and_console_is_only_simulated(capsys):
    both = Notifier([TelegramChannel("t", FakeHttp(500)), ConsoleChannel()])
    assert both.send(PERSON, MESSAGE) == "simulated"
    assert "nothing was sent" in capsys.readouterr().out
    assert Notifier([TelegramChannel("t", FakeHttp())]).send(Recipient("+49"), MESSAGE) == "failed"


@pytest.mark.parametrize("channels", ["telegram", "email", "sms", "pigeon"])
def test_half_configured_channels_stop_the_worker(channels):
    with pytest.raises(ValueError):
        build(NotifierSettings(_env_file=None, notifier_channels=channels))


@pytest.mark.parametrize("extra", [{"email": "a@b.de\nBcc: x@y.de"}, {"telegram_chat_id": "@name"}])
def test_contact_channels_are_validated(user, extra):
    details = {"name": "M", "phone": "+49 30 1", "relation": "x"} | extra
    assert user.post("/emergency-contacts", json={"details": details}).status_code == 422
