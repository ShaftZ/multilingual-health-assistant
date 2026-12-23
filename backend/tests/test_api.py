import json
from datetime import UTC, datetime

import pytest
from fakeredis import FakeRedis, FakeServer
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_redis
from app.core.config import get_settings
from app.db.session import get_engine
from app.main import app
from app.models import AuditEvent, AuthSession, Credential, HealthLog, UserKey
from conftest import random_key

PASSWORD = "correct-horse-battery"
PRESSURE = {"kind": "blood_pressure", "systolic": 150, "diastolic": 95}


@pytest.fixture
def api(engine, tmp_path, monkeypatch):
    secrets = {
        "kek_keyring": json.dumps({"active": "k1", "keys": {"k1": random_key()}}),
        "blind_index_key": random_key(),
        "redis_password": "unused",
    }
    for name, value in secrets.items():
        (tmp_path / name).write_text(value, encoding="utf-8")
    monkeypatch.setenv("SECRETS_DIR", str(tmp_path))
    get_settings.cache_clear()
    get_engine.cache_clear()
    redis = FakeRedis()
    app.dependency_overrides[get_redis] = lambda: redis
    yield
    app.dependency_overrides.clear()
    get_engine().dispose()
    get_engine.cache_clear()
    get_settings.cache_clear()
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE users, audit_events CASCADE"))


def client() -> TestClient:
    return TestClient(app, base_url="https://testserver")


def registration(email="ayse@example.de", **changes):
    return {
        "email": email,
        "password": PASSWORD,
        "full_name": "Ayşe Yılmaz",
        "language": "tr",
        "accept_health_data_processing": True,
        "policy_version": "2026-12",
    } | changes


def log_body(measurement=PRESSURE):
    return {"recorded_at": datetime.now(UTC).isoformat(), "measurement": measurement}


def count(engine, model) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(model))


@pytest.fixture
def user(api):
    with client() as http:
        assert http.post("/auth/register", json=registration()).status_code == 201
        yield http


def test_registration_sets_a_hardened_cookie_and_hashes_secrets(engine, api):
    with client() as http:
        response = http.post("/auth/register", json=registration())
        cookie = response.headers["set-cookie"].lower()
        assert all(flag in cookie for flag in ("httponly", "secure", "samesite=strict"))
        token = http.cookies["session"]
        with Session(engine) as session:
            assert session.scalar(select(Credential.password_hash)).startswith("$argon2id$")
            assert session.scalar(select(AuthSession.token_hash)) != token.encode()
        assert http.get("/me").json()["full_name"] == "Ayşe Yılmaz"


def test_registration_requires_consent_and_current_policy(engine, api):
    with client() as http:
        refused = http.post("/auth/register", json=registration(accept_health_data_processing=False))
        assert refused.status_code == 422
        outdated = http.post("/auth/register", json=registration(policy_version="2020-01"))
        assert outdated.status_code == 409
    assert count(engine, UserKey) == 0


def test_duplicate_registration_leaves_no_orphans(engine, user):
    with client() as other:
        assert other.post("/auth/register", json=registration()).status_code == 409
    assert count(engine, UserKey) == 1
    assert count(engine, Credential) == 1


def test_validation_errors_do_not_echo_input(user):
    response = user.post("/health-logs", json=log_body(PRESSURE | {"systolic": 98765}))
    assert response.status_code == 422
    assert "98765" not in response.text
    response = user.post("/auth/login", json={"email": "nope", "password": "s3cret-value"})
    assert "s3cret-value" not in response.text


def test_login_logout_and_uniform_failures(user):
    assert user.post("/auth/logout").status_code == 204
    assert user.get("/me").status_code == 401
    wrong = user.post("/auth/login", json={"email": "ayse@example.de", "password": "wrong-password"})
    unknown = user.post("/auth/login", json={"email": "nobody@example.de", "password": PASSWORD})
    assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json())
    assert wrong.status_code == 401
    assert user.post("/auth/login", json={"email": "AYSE@example.de", "password": PASSWORD}).status_code == 204
    assert user.get("/me").status_code == 200


def test_logout_revokes_a_stolen_token(user):
    stolen = user.cookies["session"]
    user.post("/auth/logout")
    with client() as thief:
        thief.cookies.set("session", stolen)
        assert thief.get("/me").status_code == 401


def test_login_is_rate_limited(user):
    body = {"email": "ayse@example.de", "password": "wrong-password"}
    codes = [user.post("/auth/login", json=body).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
    assert user.post("/auth/login", json=body | {"password": PASSWORD}).status_code == 429


def test_login_fails_closed_without_redis(user):
    server = FakeServer()
    server.connected = False
    app.dependency_overrides[get_redis] = lambda: FakeRedis(server=server)
    response = user.post("/auth/login", json={"email": "ayse@example.de", "password": PASSWORD})
    assert response.status_code == 503
    assert "set-cookie" not in response.headers


def test_health_data_roundtrip(user):
    assert user.post("/health-logs", json=log_body()).status_code == 201
    medication = {
        "details": {"name": "Metformin", "dose": "500 mg"},
        "reminder_times": ["08:00:00"],
        "starts_on": "2026-12-01",
        "ends_on": "2027-01-01",
    }
    contact = {"details": {"name": "Mehmet", "phone": "+49 30 1234", "relation": "oğul"}}
    assert user.post("/medications", json=medication).status_code == 201
    assert user.post("/emergency-contacts", json=contact).status_code == 201
    assert user.get("/health-logs").json()[0]["measurement"]["systolic"] == 150
    assert user.get("/medications").json()[0]["ends_on"] == "2027-01-01"
    assert user.get("/emergency-contacts").json()[0]["details"]["name"] == "Mehmet"
    export = user.get("/me/export")
    assert export.json()["medications"][0]["name"] == "Metformin"
    assert export.headers["cache-control"] == "no-store"


def test_users_cannot_touch_each_others_rows(user):
    row_id = user.post("/health-logs", json=log_body()).json()["id"]
    with client() as other:
        other.post("/auth/register", json=registration("other@example.de"))
        assert other.get("/health-logs").json() == []
        assert other.delete(f"/health-logs/{row_id}").status_code == 404
    assert len(user.get("/health-logs").json()) == 1
    assert user.delete(f"/health-logs/{row_id}").status_code == 204


def test_withdrawn_consent_blocks_writes_but_not_access(user):
    user.post("/health-logs", json=log_body())
    assert user.delete("/me/consent").status_code == 204
    assert user.post("/health-logs", json=log_body()).status_code == 403
    assert len(user.get("/health-logs").json()) == 1
    grant = {"accept_health_data_processing": True, "policy_version": "2026-12"}
    assert user.post("/me/consent", json=grant).status_code == 204
    assert user.post("/health-logs", json=log_body()).status_code == 201


def test_foreign_origin_is_rejected(user):
    response = user.post("/auth/logout", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert user.get("/me").status_code == 200


def test_erasure_needs_the_password_and_removes_everything(engine, user):
    user.post("/health-logs", json=log_body())
    assert user.post("/me/erase", json={"password": "wrong-password"}).status_code == 403
    assert count(engine, HealthLog) == 1
    assert user.post("/me/erase", json={"password": PASSWORD}).status_code == 204
    assert user.get("/me").status_code == 401
    for model in (HealthLog, UserKey, Credential, AuthSession):
        assert count(engine, model) == 0
    with Session(engine) as session:
        assert "user.erased" in session.scalars(select(AuditEvent.action)).all()


def test_consent_state_follows_withdrawal_and_grant(user):
    assert user.get("/me/consent").json() == {"enabled": True}
    assert user.delete("/me/consent").status_code == 204
    assert user.get("/me/consent").json() == {"enabled": False}
    body = {"accept_health_data_processing": True, "policy_version": "2026-12"}
    assert user.post("/me/consent", json=body).status_code == 204
    assert user.get("/me/consent").json() == {"enabled": True}
