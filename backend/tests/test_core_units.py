import base64
import json
import uuid
from datetime import UTC, date, datetime

import pytest
from fhir.resources.R4B.bundle import Bundle

from app.core.config import Settings
from app.schemas.sensitive import (
    BloodGlucose,
    BloodPressure,
    Measurement,
    PressureSummary,
    ReportContent,
    ReportReading,
    Spread,
    SymptomNote,
)
from app.security.crypto import KEY_SIZE, NONCE_SIZE, DecryptionError, FieldCipher, Keyring, new_data_key
from app.services import alerts, fhir_exporter
from conftest import random_key

SETTINGS = Settings()


@pytest.mark.parametrize(
    ("systolic", "expected"),
    [(60, "critical_pressure"), (84, "critical_pressure"), (85, None), (120, None), (180, None),
     (181, "critical_pressure"), (260, "critical_pressure")],
)
def test_systolic_boundaries(systolic, expected):
    assert alerts.critical_kind(BloodPressure(systolic=systolic, diastolic=50), SETTINGS) == expected


@pytest.mark.parametrize(
    ("mg_dl", "expected"),
    [(20, "critical_glucose"), (59, "critical_glucose"), (60, None), (110, None), (300, None),
     (301, "critical_glucose")],
)
def test_glucose_boundaries(mg_dl, expected):
    assert alerts.critical_kind(BloodGlucose(mg_dl=mg_dl), SETTINGS) == expected


def test_thresholds_are_configurable_and_symptoms_never_trigger():
    strict = Settings(critical_systolic_high=140)
    assert alerts.critical_kind(BloodPressure(systolic=150, diastolic=90), strict) == "critical_pressure"
    assert alerts.critical_kind(SymptomNote(text="x"), strict) is None


def test_data_and_key_encryption_keys_are_256_bit(keyring):
    assert KEY_SIZE == 32 and len(new_data_key()) == 32
    assert all(len(key) == 32 for key in keyring.keys.values())


@pytest.mark.parametrize("size", [16, 24, 31, 33])
def test_keyring_rejects_keys_that_are_not_256_bit(size):
    weak = base64.b64encode(bytes(size)).decode()
    with pytest.raises(ValueError):
        Keyring.from_json(json.dumps({"active": "k1", "keys": {"k1": weak}}))


@pytest.mark.parametrize("plaintext", [b"", "Başım dönüyor".encode(), bytes(100_000)])
def test_round_trip_adds_only_version_nonce_and_tag(plaintext):
    cipher, row = FieldCipher(new_data_key(), uuid.uuid4()), uuid.uuid4()
    blob = cipher.encrypt(plaintext, "health_logs", row)
    assert len(blob) == 1 + NONCE_SIZE + len(plaintext) + 16
    assert cipher.decrypt(blob, "health_logs", row) == plaintext


def test_key_rotation_keeps_old_data_readable_until_rewrapped():
    old_key, user, dek = random_key(), uuid.uuid4(), new_data_key()
    before = Keyring.from_json(json.dumps({"active": "k1", "keys": {"k1": old_key}}))
    kek_id, wrapped = before.wrap(dek, user)
    during = Keyring.from_json(json.dumps({"active": "k2", "keys": {"k1": old_key, "k2": random_key()}}))
    assert during.unwrap(kek_id, wrapped, user) == dek
    new_id, rewrapped = during.wrap(dek, user)
    assert new_id == "k2" and during.unwrap(new_id, rewrapped, user) == dek
    with pytest.raises(DecryptionError):
        before.unwrap(new_id, rewrapped, user)


def content(*measurements) -> ReportContent:
    moment = datetime(2026, 7, 1, 6, 0, tzinfo=UTC)
    return ReportContent(
        language="de", patient_language="tr", timezone="Europe/Berlin", generated_at=moment,
        patient_name="Ayşe <Test>", birth_date=date(1948, 3, 4),
        pressure=PressureSummary(count=1, systolic=Spread(average=150, minimum=150, maximum=150),
                                 diastolic=Spread(average=90, minimum=90, maximum=90)),
        medications=[],
        readings=[ReportReading(recorded_at=moment, measurement=item) for item in measurements],
    )


def resources(bundle: dict, kind: str) -> list[dict]:
    return [e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == kind]


def test_fhir_blood_pressure_is_one_panel_with_ucum_components():
    bundle = fhir_exporter.fhir_bundle(content(BloodPressure(systolic=150, diastolic=90)), uuid.uuid4())
    (observation,) = resources(bundle, "Observation")
    assert observation["code"]["coding"][0]["code"] == "85354-9"
    assert [(c["code"]["coding"][0]["code"], c["valueQuantity"]["value"], c["valueQuantity"]["code"])
            for c in observation["component"]] == [("8480-6", 150, "mm[Hg]"), ("8462-4", 90, "mm[Hg]")]
    assert observation["effectiveDateTime"] == "2026-07-01T08:00:00+02:00"


def test_fhir_references_resolve_and_document_validates():
    bundle = fhir_exporter.fhir_bundle(
        content(BloodPressure(systolic=150, diastolic=90, pulse=70), BloodGlucose(mg_dl=110, fasting=True),
                SymptomNote(text="Başım dönüyor", codes=["dizziness"])),
        uuid.uuid4(),
    )
    Bundle.model_validate(bundle)
    known = {entry["fullUrl"] for entry in bundle["entry"]}
    (composition,) = resources(bundle, "Composition")
    referenced = {item["reference"] for item in composition["section"][0]["entry"]}
    assert referenced <= known and composition["subject"]["reference"] in known
    assert "&lt;Test&gt;" not in composition["section"][0]["text"]["div"]


def test_fhir_ids_are_stable_for_the_same_report():
    report_id = uuid.uuid4()
    data = content(SymptomNote(text="x"))
    assert fhir_exporter.fhir_bundle(data, report_id) == fhir_exporter.fhir_bundle(data, report_id)


def test_stored_measurements_parse_back_to_the_right_type():
    from pydantic import TypeAdapter

    item = TypeAdapter(Measurement).validate_json(b'{"kind":"blood_glucose","mg_dl":90,"fasting":false}')
    assert isinstance(item, BloodGlucose)
