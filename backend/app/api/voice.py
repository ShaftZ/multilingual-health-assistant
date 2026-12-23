import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import Config, Db, RedisClient, Vault
from app.models import AuditEvent, HealthLog, Medication, MedicationReminder, User
from app.schemas.api import Input
from app.schemas.sensitive import Measurement, MedicationDetails
from app.services import nlu, records, reminders, voice_pipeline
from app.services.stt import SpeechUnavailable, WhisperTranscriber, get_transcriber
from app.services.vault import UserVault

HISTORY = 20

router = APIRouter(prefix="/voice", tags=["voice"])


class Dose(BaseModel):
    id: uuid.UUID
    due_at: datetime
    name: str
    dose: str


class Interpretation(BaseModel):
    intent: Literal["measurement", "emergency", "confirm", "reject", "unclear"]
    transcript: str
    measurements: list[Measurement] = []
    medication_taken: bool | None = None
    doses: list[Dose] = []
    doubts: list[Literal["unusual_value", "differs_from_history", "low_confidence"]] = []
    rejected: list[Literal["blood_pressure", "blood_glucose"]] = []


class SpeechRequest(Input):
    text: str = Field(min_length=1, max_length=600)
    language: Literal["tr", "de", "en"]


async def read_audio(request: Request, config: Config) -> bytes:
    if not request.headers.get("content-type", "").startswith("audio/"):
        raise HTTPException(415, "an audio body is required")
    audio = bytearray()
    async for chunk in request.stream():
        audio += chunk
        if len(audio) > config.stt_max_bytes:
            raise HTTPException(413, "audio is too large")
    if not audio:
        raise HTTPException(422, "audio is empty")
    return bytes(audio)


def limit(redis, key: str, maximum: int) -> None:
    with redis.pipeline() as pipe:
        pipe.set(key, 0, ex=60, nx=True)
        pipe.incr(key)
        if pipe.execute()[1] > maximum:
            raise HTTPException(429, "too many voice requests")


def history(db: Db, vault: UserVault) -> list:
    rows = db.scalars(
        select(HealthLog)
        .where(HealthLog.user_id == vault.user_id)
        .order_by(HealthLog.recorded_at.desc())
        .limit(HISTORY)
    )
    return [vault.unseal(row.payload_enc, Measurement, HealthLog.__tablename__, row.id) for row in rows]


def open_doses(db: Db, vault: UserVault, transcript: str, now: datetime) -> list[Dose]:
    user = db.get_one(User, vault.user_id)
    zone = ZoneInfo(user.timezone)
    day = now.astimezone(zone).date()
    reminders.plan_day(db, user, day)
    start, end = reminders.day_bounds(day, zone)
    rows = db.execute(
        select(MedicationReminder, Medication)
        .join(Medication, Medication.id == MedicationReminder.medication_id)
        .where(
            MedicationReminder.user_id == user.id,
            MedicationReminder.status == "pending",
            MedicationReminder.due_at >= start,
            MedicationReminder.due_at < end,
            MedicationReminder.due_at <= now + timedelta(hours=1),
        )
        .order_by(MedicationReminder.due_at, Medication.id)
    ).all()
    value = nlu.normalize(transcript)
    result = []
    for reminder, medication in rows:
        hour = reminder.due_at.astimezone(zone).hour
        if any(word in value for word in ("sabah", "morgen", "morning")) and hour >= 12:
            continue
        if any(word in value for word in ("akşam", "abend", "evening")) and hour < 16:
            continue
        details = vault.unseal(
            medication.details_enc, MedicationDetails, Medication.__tablename__, medication.id
        )
        result.append(Dose(id=reminder.id, due_at=reminder.due_at, name=details.name, dose=details.dose))
    return result


def interpret_text(transcript: str, expect: str) -> Interpretation | None:
    if expect == "alert":
        intent = {True: "confirm", False: "reject", None: "unclear"}[nlu.wants_alert(transcript)]
        return Interpretation(intent=intent, transcript=transcript)
    if nlu.is_emergency(transcript):
        return Interpretation(intent="emergency", transcript=transcript)
    if expect == "confirmation":
        answer = nlu.confirmation(transcript)
        intent = {True: "confirm", False: "reject", None: "unclear"}[answer]
        return Interpretation(intent=intent, transcript=transcript)
    return None


def understand(db: Db, vault: UserVault, transcript: str, language: str) -> Interpretation:
    found = voice_pipeline.extract(transcript, language)
    doses = open_doses(db, vault, transcript, datetime.now(UTC)) if found.medication_taken else []
    confidence = getattr(transcript, "number_confidence", 1.0)
    return Interpretation(
        intent="measurement" if found.measurements or doses else "unclear",
        transcript=transcript,
        measurements=found.measurements,
        medication_taken=found.medication_taken,
        doses=doses,
        doubts=voice_pipeline.doubts(found, history(db, vault), confidence),
        rejected=found.rejected,
    )


@router.post("/interpret")
def interpret(
    db: Db,
    vault: Vault,
    redis: RedisClient,
    config: Config,
    audio: Annotated[bytes, Depends(read_audio)],
    transcriber: Annotated[WhisperTranscriber, Depends(get_transcriber)],
    expect: Literal["command", "confirmation", "alert"] = "command",
) -> Interpretation:
    records.require_consent(db, vault.user_id)
    limit(redis, f"voice:{vault.user_id}", config.voice_requests_per_minute)
    language = db.get_one(User, vault.user_id).language
    try:
        transcript = transcriber.transcribe(audio, language)
    except SpeechUnavailable:
        raise HTTPException(503, "speech recognition is not available") from None
    except ValueError:
        raise HTTPException(422, "audio cannot be processed") from None
    db.add(AuditEvent(subject_id=vault.user_id, action="voice.interpreted"))
    return interpret_text(transcript, expect) or understand(db, vault, transcript, language)


@router.post("/speak", response_class=Response, responses={200: {"content": {"audio/wav": {}}}})
def speak(
    data: SpeechRequest,
    vault: Vault,
    redis: RedisClient,
    config: Config,
    speaker: Annotated[voice_pipeline.PiperSpeaker, Depends(voice_pipeline.get_speaker)],
) -> Response:
    limit(redis, f"speak:{vault.user_id}", config.speech_output_per_minute)
    try:
        audio = speaker.synthesize(data.text, data.language)
    except SpeechUnavailable:
        raise HTTPException(503, "speech synthesis is not available") from None
    return Response(audio, media_type="audio/wav")
