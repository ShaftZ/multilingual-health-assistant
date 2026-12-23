import io
import re
import wave
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from statistics import median
from threading import BoundedSemaphore

from pydantic import ValidationError

from app.core.config import get_settings
from app.schemas.sensitive import BloodGlucose, BloodPressure, SymptomNote
from app.services import nlu
from app.services.stt import SpeechUnavailable

LOW_CONFIDENCE = 0.6
HISTORY_DEVIATION = {"systolic": 40, "diastolic": 25, "mg_dl": 100}

SYMPTOMS = {
    "dizziness": r"baş(ım)? (dön(üyor|dü|mesi|üyo))|schwind(el|lig)|dizz(y|iness)",
    "headache": r"baş(ım)? ağrı(yor|sı|dı|m var)|kopfschmerz|kopfweh|headache",
    "nausea": r"mide(m)? bulan(ıyor|dı|tısı)|übelkeit|mir ist (schlecht|übel)|nause(a|ous)",
    "chest_pain": r"göğ(sü|üs)\w* .{0,12}(ağrıyor|ağrısı|ağrı var|sancı)|brustschmerz|schmerzen in der brust|chest pain",
    "dyspnea": r"nefes(im)? (alamıyorum|daralıyor|darlığı)|atemnot|keine luft|can.?t breathe|short(ness)? of breath",
    "fatigue": r"halsiz|yorgunum|bitkin|müde|erschöpft|schlapp|tired|exhausted",
    "cough": r"öksür(üyorum|ük)|husten|cough",
    "fever": r"ateşim (var|çıktı|yüksek)|fieber|fever",
}
NEGATION = re.compile(r"\b(yok|değil|kein\w*|nicht|no|not)\b")
CLAUSES = re.compile(r"(?<!\d)[,.;!?]|[,.;!?](?!\d)|\s(?:ama|ve|fakat|aber|und|but|and)\s")

MEDICATION = re.compile(r"\b(ilaç|ilac|hap(ım|lar)|tablet|medikament|medizin|pille|medication|medicine|pill)")
NOT_TAKEN = re.compile(r"\b(içmedim|almadım|unuttum|içemedim|alamadım|vergessen|nicht|keine|forgot|didn.?t|not)\b")
TAKEN = re.compile(r"\b(içtim|aldım|kullandım|genommen|eingenommen|took|taken)\b")
QUESTION = re.compile(r"\b(m[ıiuü](yim|ydim)?|habe ich|did i|have i)\b")

UNITS = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "dörd": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9}
TENS = {
    "on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50,
    "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90,
}
NUMBER_WORDS = {*UNITS, *TENS, "yüz"}
DATIVE = ("ya", "ye", "da", "de", "a", "e")
NUMERIC_CONTEXT = re.compile(r"tansiyon|nabız|nabzım|şeker")


@dataclass
class Extraction:
    measurements: list[BloodPressure | BloodGlucose | SymptomNote] = field(default_factory=list)
    medication_taken: bool | None = None
    rejected: list[str] = field(default_factory=list)
    from_words: bool = False


def _number_word(word: str) -> tuple[str, str]:
    if word in NUMBER_WORDS:
        return word, ""
    for suffix in DATIVE:
        if word.endswith(suffix) and word[: -len(suffix)] in NUMBER_WORDS:
            return word[: -len(suffix)], suffix
    return word, ""


def turkish_numbers(value: str) -> str:
    result: list[str] = []
    total: int | None = None
    rank = 0

    def flush(suffix: str = "") -> None:
        nonlocal total, rank
        if total is not None:
            result.append(f"{total}'{suffix}" if suffix else str(total))
        total, rank = None, 0

    for token in value.split():
        word = token.rstrip(".,;:!?")
        punctuation = token[len(word) :]
        stem, suffix = _number_word(word)
        if stem == "yüz":
            number, level = 100, 3
        elif stem in TENS:
            number, level = TENS[stem], 2
        elif stem in UNITS:
            number, level = UNITS[stem], 1
        else:
            flush()
            result.append(token)
            continue
        if total is not None and level >= rank:
            if level == 3 and rank == 1:
                total, rank = total * 100, 3
                number = 0
            else:
                flush()
        total, rank = (total or 0) + number, level
        if suffix or punctuation:
            flush(suffix)
            result[-1] += punctuation
    flush()
    return " ".join(result)


def find_symptoms(text: str) -> list[str]:
    found = []
    for clause in CLAUSES.split(nlu.normalize(text)):
        for code, pattern in SYMPTOMS.items():
            negated = NEGATION.search(clause) and code not in ("dyspnea",)
            if code not in found and not negated and re.search(rf"\b(?:{pattern})", clause):
                found.append(code)
    return found


def _medication_taken(clauses: list[str]) -> bool | None:
    for clause in clauses:
        if not MEDICATION.search(clause) or QUESTION.search(clause):
            continue
        if NOT_TAKEN.search(clause):
            return False
        if TAKEN.search(clause):
            return True
    return None


def _is_complaint(clause: str) -> bool:
    measured = (
        nlu.PRESSURE_WORD.search(clause)
        or nlu.GLUCOSE_WORD.search(clause)
        or nlu.PULSE.search(clause)
        or nlu.CLEAR_PAIR.search(clause)
        or nlu._looks_like_pressure(clause)
    )
    return len(clause.split()) > 1 and not measured and not MEDICATION.search(clause)


def _glucose(value: str, clauses: list[str], has_pressure: bool) -> tuple[BloodGlucose | None, bool]:
    if not nlu.GLUCOSE_WORD.search(value):
        return None, False
    scope = " ".join(c for c in clauses if nlu.GLUCOSE_WORD.search(c)) if has_pressure else value
    numbers = nlu.INTEGER.findall(scope)
    if len(numbers) != 1:
        return None, bool(re.search(r"\d", scope))
    try:
        return BloodGlucose(mg_dl=int(numbers[0]), fasting=bool(nlu.FASTING.search(value))), False
    except ValidationError:
        return None, True


def extract(transcript: str, language: str) -> Extraction:
    value = nlu.normalize(transcript)
    from_words = False
    if language == "tr" and NUMERIC_CONTEXT.search(value):
        converted = turkish_numbers(value)
        from_words, value = converted != value, converted
    found = Extraction(from_words=from_words)
    if not value:
        return found
    clauses = [clause.strip() for clause in CLAUSES.split(value) if clause and clause.strip()]
    found.medication_taken = _medication_taken(clauses)

    has_pressure = bool(
        nlu.CLEAR_PAIR.search(value) or (nlu.PRESSURE_WORD.search(value) and nlu.PAIR.search(value))
    )
    if has_pressure:
        try:
            pressure = nlu._pressure(value)
        except ValidationError:
            pressure = None
        if pressure:
            found.measurements.append(pressure)
        else:
            found.rejected.append("blood_pressure")

    glucose, glucose_rejected = _glucose(value, clauses, has_pressure)
    if glucose:
        found.measurements.append(glucose)
    if glucose_rejected:
        found.rejected.append("blood_glucose")

    codes = find_symptoms(transcript)
    if codes or any(_is_complaint(clause) for clause in clauses):
        found.measurements.append(SymptomNote(text=transcript.strip(), codes=codes))
    return found


def _unusual(item: BloodPressure | BloodGlucose) -> bool:
    if isinstance(item, BloodGlucose):
        return not 60 <= item.mg_dl <= 300
    return (
        not 80 <= item.systolic <= 200
        or not 50 <= item.diastolic <= 120
        or item.systolic - item.diastolic < 20
        or (item.pulse is not None and not 45 <= item.pulse <= 130)
    )


def doubts(found: Extraction, history: list, confidence: float) -> list[str]:
    numeric = [item for item in found.measurements if not isinstance(item, SymptomNote)]
    result = []
    if any(_unusual(item) for item in numeric):
        result.append("unusual_value")
    for item in numeric:
        earlier = [old for old in history if old.kind == item.kind]
        if len(earlier) < 3:
            continue
        for name, limit in HISTORY_DEVIATION.items():
            if hasattr(item, name) and abs(getattr(item, name) - median(getattr(o, name) for o in earlier)) > limit:
                if "differs_from_history" not in result:
                    result.append("differs_from_history")
    if numeric and (confidence < LOW_CONFIDENCE or found.from_words):
        result.append("low_confidence")
    return result


class PiperSpeaker:
    def __init__(self, model_dir: Path, voices: dict[str, str], length_scale: float):
        self._model_dir = model_dir
        self._voices = voices
        self._length_scale = length_scale
        self._loaded = {}
        self._slot = BoundedSemaphore(1)

    def synthesize(self, message: str, language: str) -> bytes:
        if not self._slot.acquire(timeout=20):
            raise SpeechUnavailable("speech synthesis is busy")
        try:
            return self._run(message, language)
        finally:
            self._slot.release()

    def _run(self, message: str, language: str) -> bytes:
        name = self._voices.get(language)
        path = self._model_dir / f"{name}.onnx"
        if not name or not path.is_file():
            raise SpeechUnavailable("voice is not installed")
        from piper import PiperVoice, SynthesisConfig

        if language not in self._loaded:
            self._loaded[language] = PiperVoice.load(str(path))
        output = io.BytesIO()
        with wave.open(output, "wb") as target:
            self._loaded[language].synthesize_wav(
                message, target, syn_config=SynthesisConfig(length_scale=self._length_scale)
            )
        return output.getvalue()


@lru_cache
def get_speaker() -> PiperSpeaker:
    settings = get_settings()
    return PiperSpeaker(settings.tts_model_dir, settings.tts_voices, settings.tts_length_scale)
