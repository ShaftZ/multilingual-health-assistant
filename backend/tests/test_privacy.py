import json
from datetime import UTC, date, datetime, time

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.models import AuditEvent, HealthLog, UserKey
from app.schemas.sensitive import BloodPressure, ContactDetails, MedicationDetails, Profile, SymptomNote
from app.security.crypto import Keyring
from app.services import privacy, records
from app.services.vault import UserVault
from conftest import random_key


@pytest.fixture
def patient(session, keyring, index_key):
    profile = Profile(email="ayse@example.de", full_name="Ayşe Yılmaz", conditions=["Diabetes Typ 2"])
    user = records.register_user(session, keyring, index_key, profile, "2026-12", language="tr")
    vault = UserVault.open(session, keyring, user.id)
    records.add_health_log(session, vault, BloodPressure(systolic=150, diastolic=95), datetime.now(UTC))
    records.add_health_log(session, vault, SymptomNote(text="Baş dönmesi"), datetime.now(UTC))
    records.add_medication(session, vault, MedicationDetails(name="Metformin", dose="500 mg"), [time(8)], date.today())
    records.add_emergency_contact(session, vault, ContactDetails(name="Mehmet", phone="+49 30 1234", relation="oğul"))
    return user


def raw_dump(session) -> bytes:
    dump = b""
    for table in ("users", "medications", "health_logs", "emergency_contacts"):
        for row in session.execute(text(f"SELECT * FROM {table}")):
            dump += b"".join(v if isinstance(v, bytes) else str(v).encode() for v in row)
    return dump


def test_database_holds_no_plaintext(session, patient):
    dump = raw_dump(session)
    for secret in ("ayse@example.de", "Ayşe", "Diabetes", "Baş dönmesi", "Metformin", "Mehmet", "systolic", "+49 30"):
        assert secret.encode() not in dump


def test_export_returns_readable_data(session, keyring, patient):
    exported = privacy.export_user(session, keyring, patient.id)
    assert exported["profile"]["full_name"] == "Ayşe Yılmaz"
    assert {log["kind"] for log in exported["health_logs"]} == {"blood_pressure", "symptom"}
    assert exported["medications"][0]["name"] == "Metformin"
    json.dumps(exported, default=str)


def test_lookup_by_email(session, index_key, patient):
    assert records.find_user_by_email(session, index_key, "AYSE@example.de").id == patient.id


def test_duplicate_email_is_rejected(session, keyring, index_key, patient):
    with pytest.raises(IntegrityError):
        records.register_user(
            session, keyring, index_key, Profile(email="ayse@example.de", full_name="X"), "2026-12"
        )


def test_withdrawn_consent_blocks_new_health_data(session, keyring, patient):
    privacy.withdraw_consent(session, patient.id, records.HEALTH_PURPOSE)
    vault = UserVault.open(session, keyring, patient.id)
    with pytest.raises(records.ConsentRequired):
        records.add_health_log(session, vault, SymptomNote(text="x"), datetime.now(UTC))


def test_erasure_removes_data_and_key_but_keeps_audit(session, patient):
    user_id = patient.id
    privacy.erase_user(session, user_id)
    for model in (HealthLog, UserKey):
        assert session.scalar(select(func.count()).select_from(model).where(model.user_id == user_id)) == 0
    actions = session.scalars(select(AuditEvent.action).where(AuditEvent.subject_id == user_id)).all()
    assert "user.erased" in actions


def test_key_rotation_rewraps_without_touching_data(session, keyring, patient):
    before = session.scalars(select(HealthLog.payload_enc)).all()
    rotated = Keyring("k2", keyring.keys | {"k2": Keyring.from_json(
        json.dumps({"active": "k2", "keys": {"k2": random_key()}})).keys["k2"]})
    assert privacy.rewrap_keys(session, rotated) == 1
    session.flush()
    assert session.scalars(select(HealthLog.payload_enc)).all() == before
    only_new = Keyring("k2", {"k2": rotated.keys["k2"]})
    assert privacy.export_user(session, only_new, patient.id)["health_logs"]
