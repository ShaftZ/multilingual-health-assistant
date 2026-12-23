from sqlalchemy import text

from test_api import api, client, registration, user

PERIOD = {"period_start": "2026-11-01", "period_end": "2026-11-30", "language": "de"}


def log(http, recorded_at, **measurement):
    response = http.post("/health-logs", json={"recorded_at": recorded_at, "measurement": measurement})
    assert response.status_code == 201


def test_report_summarises_only_the_period_in_the_patients_timezone(user):
    pressure = {"kind": "blood_pressure", "diastolic": 80}
    log(user, "2026-10-31T23:30:00+01:00", systolic=250, **pressure)
    log(user, "2026-11-01T00:30:00+01:00", systolic=130, **pressure)
    log(user, "2026-11-30T23:30:00+01:00", systolic=141, pulse=70, **pressure)
    log(user, "2026-12-01T00:30:00+01:00", systolic=251, **pressure)
    log(user, "2026-11-10T08:00:00+01:00", kind="blood_glucose", mg_dl=100, fasting=True)
    log(user, "2026-11-10T14:00:00+01:00", kind="blood_glucose", mg_dl=180, fasting=False)
    log(user, "2026-11-11T09:00:00+01:00", kind="symptom", text="Başım dönüyor")
    content = user.post("/reports", json=PERIOD).json()["content"]
    assert content["pressure"]["count"] == 2
    assert content["pressure"]["systolic"] == {"average": 136, "minimum": 130, "maximum": 141}
    assert content["pressure"]["pulse"] == {"average": 70, "minimum": 70, "maximum": 70}
    assert content["glucose_fasting"]["mg_dl"]["average"] == 100
    assert content["glucose_other"]["mg_dl"]["average"] == 180
    assert [r["measurement"]["kind"] for r in content["readings"]][-2] == "symptom"
    assert (content["patient_name"], content["patient_language"]) == ("Ayşe Yılmaz", "tr")


def test_report_lists_medications_overlapping_the_period(user):
    for name, starts, ends in [
        ("Aktif", "2026-10-01", None),
        ("Biten", "2026-09-01", "2026-10-15"),
        ("Gelecek", "2026-12-05", None),
    ]:
        body = {"details": {"name": name, "dose": "1"}, "reminder_times": ["08:00"], "starts_on": starts}
        assert user.post("/medications", json=body | ({"ends_on": ends} if ends else {})).status_code == 201
    content = user.post("/reports", json=PERIOD).json()["content"]
    assert [item["name"] for item in content["medications"]] == ["Aktif"]


def test_report_is_stored_encrypted_and_is_a_snapshot(engine, user):
    log(user, "2026-11-11T09:00:00+01:00", kind="symptom", text="Başım dönüyor")
    created = user.post("/reports", json=PERIOD).json()
    with engine.connect() as connection:
        blob = connection.execute(text("SELECT content_enc FROM medical_reports")).scalar_one()
    assert "Ayşe".encode() not in blob and "dönüyor".encode() not in blob
    row_id = user.get("/health-logs").json()[0]["id"]
    user.delete(f"/health-logs/{row_id}")
    stored = user.get(f"/reports/{created['id']}").json()
    assert len(stored["content"]["readings"]) == 1
    assert user.get("/me/export").json()["medical_reports"][0]["patient_name"] == "Ayşe Yılmaz"


def test_report_access_rules(user):
    report_id = user.post("/reports", json=PERIOD).json()["id"]
    with client() as other:
        other.post("/auth/register", json=registration("other@example.de"))
        assert other.get("/reports").json() == []
        assert other.get(f"/reports/{report_id}").status_code == 404
        assert other.delete(f"/reports/{report_id}").status_code == 404
    user.delete("/me/consent")
    assert user.post("/reports", json=PERIOD).status_code == 403
    assert user.get(f"/reports/{report_id}").status_code == 200
    assert user.delete(f"/reports/{report_id}").status_code == 204


def test_report_rejects_a_bad_period(user):
    backwards = PERIOD | {"period_start": "2026-12-01"}
    too_long = PERIOD | {"period_start": "2024-01-01"}
    assert user.post("/reports", json=backwards).status_code == 422
    assert user.post("/reports", json=too_long).status_code == 422
