import pytest

from app.main import app
from app.schemas.sensitive import BloodGlucose, BloodPressure, SymptomNote
from app.services import nlu, voice_pipeline
from app.services.stt import SpeechUnavailable, WhisperTranscriber, get_transcriber
from test_api import api, user

AUDIO = {"Content-Type": "audio/webm"}


def first(text):
    found = voice_pipeline.extract(text, "tr").measurements
    return found[0] if found else None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Tansiyonum 14'e 9", BloodPressure(systolic=140, diastolic=90)),
        ("Tansiyonum 140/90, nabız 72.", BloodPressure(systolic=140, diastolic=90, pulse=72)),
        ("Mein Blutdruck ist 135 zu 85, Puls 66", BloodPressure(systolic=135, diastolic=85, pulse=66)),
        ("My blood pressure is 120 over 80", BloodPressure(systolic=120, diastolic=80)),
        ("Tansiyonum 140-90, nabzım 72.", BloodPressure(systolic=140, diastolic=90, pulse=72)),
        ("Tansiyonum 13-8.", BloodPressure(systolic=130, diastolic=80)),
        ("Tansiyonum 14'de 9.", BloodPressure(systolic=140, diastolic=90)),
        ("2-3 gündür başım ağrıyor", SymptomNote(text="2-3 gündür başım ağrıyor", codes=["headache"])),
        ("Açken şekerim 110", BloodGlucose(mg_dl=110, fasting=True)),
        ("Mein Blutzucker ist 145", BloodGlucose(mg_dl=145)),
        ("Başım dönüyor", SymptomNote(text="Başım dönüyor", codes=["dizziness"])),
    ],
)
def test_measurements_are_recognised(text, expected):
    assert first(text) == expected


@pytest.mark.parametrize(
    "text",
    ["", "Tansiyonum yüksek", "Blutdruck 80 zu 120", "Zucker 6,5", "Şekerim 110 ya da 120", "Tansiyon 900/90", "Zansiyonum 14'de 9."],
)
def test_ambiguous_numbers_are_not_guessed(text):
    assert first(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "İMDAT",
        "Göğsümde ağrı var",
        "Nefes alamıyorum",
        "Ich habe Brustschmerzen",
        "Ich bekomme keine Luft",
        "I have chest pain",
    ],
)
def test_emergencies_are_recognised(text):
    assert nlu.is_emergency(text)


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("Evet.", True),
        ("Ja, speichern", True),
        ("Hayır", False),
        ("No, save", False),
        ("Ja nein", False),
        ("Evet ama yarın bakarız", None),
        ("Hmm", None),
        ("", None),
    ],
)
def test_confirmation_never_guesses_yes(text, answer):
    assert nlu.confirmation(text) is answer


class Spoken:
    def __init__(self, text: str):
        self.text = text

    def transcribe(self, audio: bytes, language: str) -> str:
        assert language == "tr"
        return self.text


def say(text: str) -> None:
    app.dependency_overrides[get_transcriber] = lambda: Spoken(text)


def test_voice_proposes_but_never_saves(user):
    say("Tansiyonum 14'e 9")
    response = user.post("/voice/interpret", content=b"audio", headers=AUDIO)
    assert response.json()["measurements"][0]["systolic"] == 140
    assert user.get("/health-logs").json() == []
    say("evet")
    answer = user.post("/voice/interpret?expect=confirmation", content=b"audio", headers=AUDIO)
    assert answer.json()["intent"] == "confirm"


def test_emergency_wins_over_confirmation(user):
    say("evet nefes alamıyorum")
    response = user.post("/voice/interpret?expect=confirmation", content=b"audio", headers=AUDIO)
    assert response.json()["intent"] == "emergency"


def test_voice_limits(user):
    say("evet")
    assert user.post("/voice/interpret", content=b"x", headers={"Content-Type": "text/plain"}).status_code == 415
    assert user.post("/voice/interpret", content=b"x" * 2_000_001, headers=AUDIO).status_code == 413
    codes = [user.post("/voice/interpret", content=b"a", headers=AUDIO).status_code for _ in range(21)]
    assert codes[-1] == 429


def test_voice_needs_login_and_consent(user):
    say("evet")
    user.delete("/me/consent")
    assert user.post("/voice/interpret", content=b"a", headers=AUDIO).status_code == 403
    user.post("/auth/logout")
    assert user.post("/voice/interpret", content=b"a", headers=AUDIO).status_code == 401


def test_missing_model_is_reported_as_unavailable(tmp_path):
    with pytest.raises(SpeechUnavailable):
        WhisperTranscriber(tmp_path, 30).transcribe(b"audio", "de")
