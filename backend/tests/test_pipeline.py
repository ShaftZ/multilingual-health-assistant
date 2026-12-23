import io
import json

import pytest
from fhir.resources.R4B.bundle import Bundle
from pypdf import PdfReader

from app.main import app
from app.schemas.sensitive import BloodGlucose, BloodPressure, SymptomNote
from app.services import voice_pipeline
from app.services.stt import SpeechUnavailable, Transcript, get_transcriber
from test_api import api, client, registration, user

AUDIO = {"Content-Type": "audio/webm"}
SENTENCE = "Sabah ilacımı içtim ama tansiyonum 16'ya 10 çıktı ve başım dönüyor"
PERIOD = {"period_start": "2026-11-01", "period_end": "2026-11-30", "language": "tr"}


def extract(text, language="tr"):
    return voice_pipeline.extract(text, language)


def say(http, sentence, confidence=1.0):
    class Fake:
        def transcribe(self, audio, language):
            result = Transcript(sentence)
            result.number_confidence = confidence
            return result

    app.dependency_overrides[get_transcriber] = Fake
    try:
        return http.post("/voice/interpret?expect=command", content=b"x", headers=AUDIO).json()
    finally:
        app.dependency_overrides.pop(get_transcriber)


def log(http, **measurement):
    body = {"recorded_at": "2026-11-05T08:00:00+01:00", "measurement": measurement}
    assert http.post("/health-logs", json=body).status_code == 201


def test_one_sentence_yields_every_entity():
    found = extract(SENTENCE)
    assert found.medication_taken is True and found.rejected == []
    assert found.measurements == [
        BloodPressure(systolic=160, diastolic=100),
        SymptomNote(text=SENTENCE, codes=["dizziness"]),
    ]


def test_german_sentence():
    found = extract("Ich habe meine Tablette genommen, Blutdruck 150 zu 95 und mir ist übel", "de")
    assert found.medication_taken is True
    assert [m.kind for m in found.measurements] == ["blood_pressure", "symptom"]
    assert found.measurements[1].codes == ["nausea"]


@pytest.mark.parametrize(
    ("sentence", "taken"),
    [
        ("İlacımı içmedim", False),
        ("Hapımı almayı unuttum", False),
        ("İlacımı içtim mi", None),
        ("Tansiyon ilacımı içtim", True),
        ("Ich habe die Tablette nicht genommen", False),
        ("Tansiyonum 14'e 9", None),
    ],
)
def test_medication_statements(sentence, taken):
    assert extract(sentence).medication_taken is taken


@pytest.mark.parametrize("sentence", ["Başım dönmüyor", "Baş ağrım yok", "Kein Schwindel", "I have no headache"])
def test_negated_symptoms_get_no_code(sentence):
    assert voice_pipeline.find_symptoms(sentence) == []


@pytest.mark.parametrize(
    "sentence",
    ["Tansiyonum on altıya on", "Tansiyonum yüz altmışa yüz", "Tansiyonum on altıya on çıktı"],
)
def test_spoken_turkish_numbers(sentence):
    assert extract(sentence).measurements == [BloodPressure(systolic=160, diastolic=100)]


def test_softened_consonant_in_number_words():
    assert extract("Tansiyonum on dörde dokuz").measurements == [BloodPressure(systolic=140, diastolic=90)]


def test_punctuation_between_number_words():
    found = extract("Tansiyonum yüz kırka doksan, nabız yetmiş iki.")
    assert found.measurements == [BloodPressure(systolic=140, diastolic=90, pulse=72)]


def test_numbers_written_as_words_are_always_doubted():
    misheard = extract("Açken şekerimi yüz oğun.")
    assert voice_pipeline.doubts(misheard, [], 1.0) == ["low_confidence"]
    assert voice_pipeline.doubts(extract("Açken şekerim 110"), [], 1.0) == []


@pytest.mark.parametrize("sentence", ["Tansiyon 160 bölü 100", "160 bölü 100"])
def test_divided_by_means_a_pressure_pair(sentence):
    assert extract(sentence).measurements == [BloodPressure(systolic=160, diastolic=100)]


def test_turkish_number_words_in_glucose():
    assert extract("Şekerim yüz on").measurements == [BloodGlucose(mg_dl=110)]


@pytest.mark.parametrize(
    "sentence",
    ["Tansiyonum 60'a 10", "Tansiyonum 6'ya 10", "Tansiyonum 16'ya 100", "Tansiyonum 900'e 90"],
)
def test_impossible_pressure_is_rejected_not_guessed(sentence):
    found = extract(sentence)
    assert found.measurements == [] and found.rejected == ["blood_pressure"]


def test_rejected_number_keeps_the_rest_of_the_sentence():
    found = extract("Tansiyonum 60'a 10 ve başım dönüyor")
    assert found.rejected == ["blood_pressure"]
    assert [m.kind for m in found.measurements] == ["symptom"]


def test_possible_but_unusual_values_and_low_confidence_are_doubted():
    found = extract("Tansiyonum 60'a 40")
    assert voice_pipeline.doubts(found, [], 1.0) == ["unusual_value"]
    normal = extract("Tansiyonum 13'e 8")
    assert voice_pipeline.doubts(normal, [], 0.3) == ["low_confidence"]
    assert voice_pipeline.doubts(normal, [], 0.9) == []


def test_large_jump_from_own_history_is_doubted(user):
    for _ in range(3):
        log(user, kind="blood_pressure", systolic=125, diastolic=80)
    assert say(user, "Tansiyonum 17'ye 10")["doubts"] == ["differs_from_history"]
    assert say(user, "Tansiyonum 13'e 8")["doubts"] == []


def test_voice_offers_the_open_dose(engine, user):
    body = {"details": {"name": "Ramipril", "dose": "5 mg"}, "reminder_times": ["00:00"], "starts_on": "2026-01-01"}
    assert user.post("/medications", json=body).status_code == 201
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE medications SET created_at = '2026-01-01'")
    result = say(user, SENTENCE)
    assert result["intent"] == "measurement" and [d["name"] for d in result["doses"]] == ["Ramipril"]
    assert user.post(f"/reminders/{result['doses'][0]['id']}", json={"status": "taken"}).status_code == 204
    assert say(user, SENTENCE)["doses"] == []


def test_symptom_codes_are_set_by_the_server(user):
    log(user, kind="symptom", text="Başım dönüyor", codes=["fever"])
    assert user.get("/health-logs").json()[0]["measurement"]["codes"] == ["dizziness"]


def report(user):
    log(user, kind="blood_pressure", systolic=160, diastolic=100, pulse=72)
    log(user, kind="blood_glucose", mg_dl=110, fasting=True)
    log(user, kind="symptom", text="Başım dönüyor")
    log(user, kind="symptom", text='Dizim ağrıyor <img src="file:///etc/passwd"/> & <b>')
    return user.post("/reports", json=PERIOD).json()["id"]


def test_fhir_document_is_structurally_valid(user):
    response = user.get(f"/reports/{report(user)}/fhir")
    assert response.headers["content-disposition"].endswith('.json"')
    assert "Ay" not in response.headers["content-disposition"]
    bundle = Bundle.model_validate(response.json())
    assert bundle.type == "document" and bundle.entry[0].resource.__class__.__name__ == "Composition"
    text = json.dumps(response.json(), ensure_ascii=False)
    for code in ("85354-9", "8480-6", "8462-4", "8867-4", "41653-7", "404640003", "Systolischer Blutdruck", "Schwindel"):
        assert code in text
    urls = [entry["fullUrl"] for entry in response.json()["entry"]]
    assert len(urls) == len(set(urls))


def test_german_pdf_shows_turkish_text_and_ignores_markup(user):
    response = user.get(f"/reports/{report(user)}/pdf")
    assert response.headers["content-type"] == "application/pdf"
    text = "".join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)
    for expected in ("Gesundheitsbericht", "Ayşe Yılmaz", "Systolischer Blutdruck", "Schwindel", "Başım dönüyor", "<img"):
        assert expected in text


def test_exports_are_private(user):
    identifier = report(user)
    with client() as other:
        other.post("/auth/register", json=registration("other@example.de"))
        assert other.get(f"/reports/{identifier}/pdf").status_code == 404
        assert other.get(f"/reports/{identifier}/fhir").status_code == 404


def test_speech_endpoint(user):
    class Speaker:
        def synthesize(self, message, language):
            if language == "en":
                raise SpeechUnavailable("missing")
            return b"RIFFfake"

    app.dependency_overrides[voice_pipeline.get_speaker] = Speaker
    try:
        ok = user.post("/voice/speak", json={"text": "Kaydedildi", "language": "tr"})
        assert ok.status_code == 200 and ok.headers["content-type"] == "audio/wav"
        assert user.post("/voice/speak", json={"text": "Saved", "language": "en"}).status_code == 503
        assert user.post("/voice/speak", json={"text": "x" * 601, "language": "tr"}).status_code == 422
        with client() as anonymous:
            assert anonymous.post("/voice/speak", json={"text": "a", "language": "tr"}).status_code == 401
    finally:
        app.dependency_overrides.pop(voice_pipeline.get_speaker)
