from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.api.deps import Config, Db, RedisClient, Vault
from app.models import AuditEvent, User
from app.schemas.sensitive import Measurement
from app.services import nlu, records
from app.services.stt import SpeechUnavailable, WhisperTranscriber, get_transcriber

router = APIRouter(prefix="/voice", tags=["voice"])


class Interpretation(BaseModel):
    intent: Literal["measurement", "emergency", "confirm", "reject", "unclear"]
    transcript: str
    measurement: Measurement | None = None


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


def interpret_text(transcript: str, expect: str) -> Interpretation:
    if expect == "alert":
        intent = {True: "confirm", False: "reject", None: "unclear"}[nlu.wants_alert(transcript)]
        return Interpretation(intent=intent, transcript=transcript)
    if nlu.is_emergency(transcript):
        return Interpretation(intent="emergency", transcript=transcript)
    if expect == "confirmation":
        answer = nlu.confirmation(transcript)
        intent = {True: "confirm", False: "reject", None: "unclear"}[answer]
        return Interpretation(intent=intent, transcript=transcript)
    found = nlu.measurement(transcript)
    return Interpretation(
        intent="measurement" if found else "unclear", transcript=transcript, measurement=found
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
    key = f"voice:{vault.user_id}"
    with redis.pipeline() as pipe:
        pipe.set(key, 0, ex=60, nx=True)
        pipe.incr(key)
        if pipe.execute()[1] > config.voice_requests_per_minute:
            raise HTTPException(429, "too many voice requests")
    language = db.get_one(User, vault.user_id).language
    try:
        transcript = transcriber.transcribe(audio, language)
    except SpeechUnavailable:
        raise HTTPException(503, "speech recognition is not available") from None
    except ValueError:
        raise HTTPException(422, "audio cannot be processed") from None
    db.add(AuditEvent(subject_id=vault.user_id, action="voice.interpreted"))
    return interpret_text(transcript, expect)
