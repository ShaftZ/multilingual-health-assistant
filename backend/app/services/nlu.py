import re

from pydantic import ValidationError

from app.schemas.sensitive import BloodGlucose, BloodPressure, SymptomNote

EMERGENCY = (
    r"imdat",
    r"nefes(im)? (alamıyorum|daralıyor)",
    r"göğ(sü|üs)\w* .{0,12}(ağrı|sancı)",
    r"bayıl(ıyorum|dım|acağım)",
    r"felç",
    r"kalp krizi",
    r"hilfe",
    r"notfall",
    r"keine luft",
    r"brustschmerz",
    r"schmerzen in der brust",
    r"ohnmächtig",
    r"herzinfarkt",
    r"schlaganfall",
    r"help me",
    r"emergency",
    r"chest pain",
    r"can.?t breathe",
    r"heart attack",
    r"stroke",
)
YES = {"evet", "tamam", "kaydet", "ja", "speichern", "yes", "save", "ok", "okay"}
NO = {"hayır", "iptal", "yanlış", "nein", "abbrechen", "falsch", "no", "cancel", "wrong"}

PRESSURE_WORD = re.compile(r"tansiyon|blutdruck|blood pressure")
PULSE = re.compile(r"(?:nabız|nabzım|puls|pulse)\D{0,12}?(\d{2,3})")
SUFFIX = r"['’]\s*[yd]?[ea]\b"
PAIR = re.compile(rf"(\d{{1,3}})\s*(?:/|-|zu\b|über\b|over\b|{SUFFIX})\s*(\d{{1,3}})")
SPOKEN_PAIR = re.compile(rf"(\d{{1,2}})\s*{SUFFIX}\s*(\d{{1,2}})")
CLEAR_PAIR = re.compile(r"\d{2,3}\s*(?:/|zu\b|over\b)\s*\d{2,3}")
GLUCOSE_WORD = re.compile(r"şeker|zucker|sugar|glucose|glukose")
FASTING = re.compile(r"aç karn|açken|açlık|nüchtern|fasting")
INTEGER = re.compile(r"(?<![\d.,])\d{2,3}(?![.,]?\d)")


def normalize(text: str) -> str:
    return " ".join(text.replace("İ", "i").casefold().split())


def is_emergency(text: str) -> bool:
    value = normalize(text)
    return any(re.search(rf"\b{pattern}", value) for pattern in EMERGENCY)


def confirmation(text: str) -> bool | None:
    words = re.findall(r"\w+", normalize(text))
    if not words or len(words) > 3:
        return None
    if any(word in NO for word in words):
        return False
    return True if all(word in YES for word in words) else None


def wants_alert(text: str) -> bool | None:
    words = re.findall(r"\w+", normalize(text))
    if any(word in NO for word in words):
        return False
    return True if any(word in YES for word in words) or is_emergency(text) else None


def _pressure(value: str) -> BloodPressure | None:
    pulse = PULSE.search(value)
    rest = value[: pulse.start()] + value[pulse.end() :] if pulse else value
    pair = PAIR.search(rest)
    if not pair:
        return None
    systolic, diastolic = int(pair[1]), int(pair[2])
    if systolic <= 30 and diastolic <= 20:
        systolic, diastolic = systolic * 10, diastolic * 10
    return BloodPressure(systolic=systolic, diastolic=diastolic, pulse=int(pulse[1]) if pulse else None)


def _looks_like_pressure(value: str) -> bool:
    pair = SPOKEN_PAIR.search(value)
    return bool(pair) and 8 <= int(pair[1]) <= 25 and 4 <= int(pair[2]) <= 15


def measurement(text: str) -> BloodPressure | BloodGlucose | SymptomNote | None:
    value = normalize(text)
    if not value:
        return None
    try:
        if PRESSURE_WORD.search(value) or CLEAR_PAIR.search(value):
            return _pressure(value)
        if GLUCOSE_WORD.search(value):
            numbers = INTEGER.findall(value)
            if len(numbers) != 1:
                return None
            return BloodGlucose(mg_dl=int(numbers[0]), fasting=bool(FASTING.search(value)))
        if _looks_like_pressure(value):
            return None
        return SymptomNote(text=text.strip())
    except ValidationError:
        return None
