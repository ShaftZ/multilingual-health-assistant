import io
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore

from app.core.config import get_settings


HINTS = {
    "tr": "Tansiyon, nabız, şeker, göğsüm ağrıyor, nefes, baş dönmesi. Evet. Hayır.",
    "de": "Blutdruck, Puls, Blutzucker, Brustschmerzen, Atemnot, Schwindel. Ja. Nein.",
    "en": "Blood pressure, pulse, blood sugar, chest pain, breathing, dizziness. Yes. No.",
}


class SpeechUnavailable(Exception):
    pass


class Transcript(str):
    number_confidence: float = 1.0


class WhisperTranscriber:
    def __init__(self, model_dir: Path, max_seconds: int):
        self._model_dir = model_dir
        self._max_seconds = max_seconds
        self._model = None
        self._slot = BoundedSemaphore(1)

    def transcribe(self, audio: bytes, language: str) -> str:
        if not self._slot.acquire(timeout=20):
            raise SpeechUnavailable("speech recognition is busy")
        try:
            return self._run(audio, language)
        finally:
            self._slot.release()

    def _run(self, audio: bytes, language: str) -> str:
        if self._model is None:
            if not (self._model_dir / "model.bin").is_file():
                raise SpeechUnavailable("speech model is not installed")
            from faster_whisper import WhisperModel

            self._model = WhisperModel(str(self._model_dir), device="cpu", compute_type="int8")
        try:
            segments, info = self._model.transcribe(
                io.BytesIO(audio),
                language=language,
                vad_filter=True,
                condition_on_previous_text=False,
                initial_prompt=HINTS[language],
                word_timestamps=True,
            )
            if info.duration > self._max_seconds:
                raise ValueError("audio is too long")
            segments = list(segments)
            result = Transcript(" ".join(segment.text.strip() for segment in segments))
            result.number_confidence = min(
                (
                    word.probability
                    for segment in segments
                    for word in segment.words or []
                    if any(char.isdigit() for char in word.word)
                ),
                default=1.0,
            )
            return result
        except OSError as error:
            raise ValueError("audio cannot be decoded") from error


@lru_cache
def get_transcriber() -> WhisperTranscriber:
    settings = get_settings()
    return WhisperTranscriber(settings.stt_model_dir, settings.stt_max_seconds)
