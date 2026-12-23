from zoneinfo import ZoneInfo

from app.schemas.sensitive import AlertPayload, BloodGlucose, BloodPressure
from app.services.notifier import Message

TEXT = {
    "de": {
        "manual": "{name} braucht möglicherweise Hilfe.",
        "critical_pressure": "{name}: Ein Blutdruckwert liegt außerhalb der eingestellten Grenzen.",
        "critical_glucose": "{name}: Ein Blutzuckerwert liegt außerhalb der eingestellten Grenzen.",
        "missed_medication": "{name} hat eine Medikamenteneinnahme nicht bestätigt.",
        "call": "Bitte rufen Sie jetzt an. Bei Lebensgefahr: 112.",
        "pressure": "Blutdruck", "pulse": "Puls", "glucose": "Blutzucker", "due": "Geplant um",
        "subject": "Gesundheitsassistent: Bitte melden Sie sich",
    },
    "tr": {
        "manual": "{name} yardıma ihtiyaç duyuyor olabilir.",
        "critical_pressure": "{name}: Bir tansiyon değeri belirlenen sınırların dışında.",
        "critical_glucose": "{name}: Bir kan şekeri değeri belirlenen sınırların dışında.",
        "missed_medication": "{name} bir ilaç saatini onaylamadı.",
        "call": "Lütfen şimdi arayın. Hayati tehlikede: 112.",
        "pressure": "Tansiyon", "pulse": "Nabız", "glucose": "Kan şekeri", "due": "Planlanan saat",
        "subject": "Sağlık Asistanı: Lütfen arayın",
    },
    "en": {
        "manual": "{name} may need help.",
        "critical_pressure": "{name}: a blood pressure value is outside the set limits.",
        "critical_glucose": "{name}: a blood sugar value is outside the set limits.",
        "missed_medication": "{name} did not confirm a medication dose.",
        "call": "Please call now. If life is at risk: 112.",
        "pressure": "Blood pressure", "pulse": "Pulse", "glucose": "Blood sugar", "due": "Scheduled at",
        "subject": "Health assistant: please call",
    },
}


def _lines(language: str, payload: AlertPayload, zone: ZoneInfo) -> list[str]:
    words = TEXT[language]
    lines = []
    for reading in payload.readings:
        item = reading.measurement
        moment = reading.recorded_at.astimezone(zone).strftime("%d.%m. %H:%M")
        if isinstance(item, BloodPressure):
            pulse = f", {words['pulse']} {item.pulse}" if item.pulse is not None else ""
            lines.append(f"{words['pressure']} {item.systolic}/{item.diastolic}{pulse} ({moment})")
        elif isinstance(item, BloodGlucose):
            lines.append(f"{words['glucose']} {item.mg_dl} mg/dl ({moment})")
    lines += [f"{words['due']}: {due.astimezone(zone).strftime('%d.%m. %H:%M')}" for due in payload.missed]
    return lines


def render(kind: str, language: str, name: str, payload: AlertPayload, zone: ZoneInfo) -> Message:
    name = " ".join(name.split())
    languages = [language] if language == "de" else [language, "de"]
    blocks, short = [], []
    for code in languages:
        words = TEXT[code]
        head = words[kind].format(name=name)
        lines = _lines(code, payload, zone)
        blocks.append("\n".join([head, *lines, words["call"]]))
        if code == language:
            short = [head, *lines[:1], words["call"]]
    return Message(TEXT[language]["subject"], "\n\n".join(blocks), " ".join(short))
