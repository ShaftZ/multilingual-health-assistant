import io
import uuid
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from app.schemas.sensitive import BloodGlucose, BloodPressure, ReportContent, ReportReading, SymptomNote

LOINC = "http://loinc.org"
SNOMED = "http://snomed.info/sct"
UCUM = "http://unitsofmeasure.org"
CATEGORY = "http://terminology.hl7.org/CodeSystem/observation-category"

SYMPTOM_TERMS = {
    "dizziness": ("404640003", "Dizziness", "Schwindel"),
    "headache": ("25064002", "Headache", "Kopfschmerzen"),
    "nausea": ("422587007", "Nausea", "Übelkeit"),
    "chest_pain": ("29857009", "Chest pain", "Thoraxschmerz"),
    "dyspnea": ("267036007", "Dyspnea", "Dyspnoe"),
    "fatigue": ("84229001", "Fatigue", "Abgeschlagenheit"),
    "cough": ("49727002", "Cough", "Husten"),
    "fever": ("386661006", "Fever", "Fieber"),
}
LANGUAGES = {"tr": "Türkisch", "de": "Deutsch", "en": "Englisch"}
NOTICE = (
    "Patientenberichtete Daten aus häuslicher Selbstmessung. Nicht ärztlich geprüft. "
    "Die Zusammenfassung enthält keine Bewertung und keine Diagnose."
)
FONTS = (
    ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu"),
    ("arial.ttf", "arialbd.ttf", "C:/Windows/Fonts"),
)


def _date(value) -> str:
    return value.strftime("%d.%m.%Y")


def _moment(reading: ReportReading, zone: ZoneInfo) -> str:
    return reading.recorded_at.astimezone(zone).strftime("%d.%m.%Y %H:%M")


def _spread(name: str, unit: str, count: int, spread) -> str:
    return f"{name} (n={count}): Mittelwert {spread.average} {unit}, Spanne {spread.minimum}–{spread.maximum} {unit}."


def symptom_counts(content: ReportContent) -> Counter:
    return Counter(
        code
        for reading in content.readings
        if isinstance(reading.measurement, SymptomNote)
        for code in reading.measurement.codes
    )


def clinical_summary(content: ReportContent) -> list[str]:
    lines = []
    if pressure := content.pressure:
        lines.append(_spread("Systolischer Blutdruck", "mmHg", pressure.count, pressure.systolic))
        lines.append(_spread("Diastolischer Blutdruck", "mmHg", pressure.count, pressure.diastolic))
        if pulse := pressure.pulse:
            lines.append(f"Herzfrequenz: Mittelwert {pulse.average}/min, Spanne {pulse.minimum}–{pulse.maximum}/min.")
    for name, summary in (
        ("Blutzucker nüchtern (kapillär)", content.glucose_fasting),
        ("Blutzucker, nicht als nüchtern angegeben (kapillär)", content.glucose_other),
    ):
        if summary:
            lines.append(_spread(name, "mg/dl", summary.count, summary.mg_dl))
    if counts := symptom_counts(content):
        listed = ", ".join(f"{SYMPTOM_TERMS[code][2]} ({number}×)" for code, number in counts.most_common())
        lines.append(f"Selbstberichtete Beschwerden: {listed}.")
    return lines or ["Im Zeitraum wurden keine Werte erfasst."]


def _coding(system: str, code: str, display: str) -> dict:
    return {"system": system, "code": code, "display": display}


def _quantity(value: int, unit: str, code: str) -> dict:
    return {"value": value, "unit": unit, "system": UCUM, "code": code}


def _observation(patient: str, moment: str, category: str, code: dict, **extra) -> dict:
    return {
        "resourceType": "Observation",
        "status": "final",
        "category": [{"coding": [{"system": CATEGORY, "code": category}]}],
        "code": code,
        "subject": {"reference": patient},
        "performer": [{"reference": patient}],
        "effectiveDateTime": moment,
    } | extra


def _observations(content: ReportContent, patient: str) -> list[dict]:
    zone = ZoneInfo(content.timezone)
    result = []
    for reading in content.readings:
        moment = reading.recorded_at.astimezone(zone).isoformat(timespec="seconds")
        item = reading.measurement
        if isinstance(item, BloodPressure):
            components = [
                {
                    "code": {"coding": [_coding(LOINC, code, display)]},
                    "valueQuantity": _quantity(value, "mmHg", "mm[Hg]"),
                }
                for code, display, value in (
                    ("8480-6", "Systolic blood pressure", item.systolic),
                    ("8462-4", "Diastolic blood pressure", item.diastolic),
                )
            ]
            code = {"coding": [_coding(LOINC, "85354-9", "Blood pressure panel with all children optional")], "text": "Blutdruck"}
            result.append(_observation(patient, moment, "vital-signs", code, component=components))
            if item.pulse is not None:
                code = {"coding": [_coding(LOINC, "8867-4", "Heart rate")], "text": "Herzfrequenz"}
                result.append(
                    _observation(patient, moment, "vital-signs", code, valueQuantity=_quantity(item.pulse, "/min", "/min"))
                )
        elif isinstance(item, BloodGlucose):
            code = {
                "coding": [_coding(LOINC, "41653-7", "Glucose [Mass/volume] in Capillary blood by Glucometer")],
                "text": "Blutzucker nüchtern" if item.fasting else "Blutzucker",
            }
            result.append(
                _observation(patient, moment, "laboratory", code, valueQuantity=_quantity(item.mg_dl, "mg/dL", "mg/dL"))
            )
        else:
            code = {"coding": [_coding(LOINC, "75325-1", "Symptom")], "text": "Beschwerde"}
            note = [{"text": f"Originalwortlaut ({LANGUAGES[content.patient_language]}): {item.text}"}]
            if not item.codes:
                result.append(_observation(patient, moment, "survey", code, valueString=item.text, note=note))
            for symptom in item.codes:
                concept, english, german = SYMPTOM_TERMS[symptom]
                value = {"coding": [_coding(SNOMED, concept, english)], "text": german}
                result.append(_observation(patient, moment, "survey", code, valueCodeableConcept=value, note=note))
    return result


def fhir_bundle(content: ReportContent, report_id: uuid.UUID) -> dict:
    def urn(key: str) -> str:
        return f"urn:uuid:{uuid.uuid5(report_id, key)}"

    patient_reference = urn("patient")
    patient = {
        "resourceType": "Patient",
        "name": [{"text": content.patient_name}],
        "communication": [{"language": {"coding": [{"system": "urn:ietf:bcp:47", "code": content.patient_language}]}}],
    }
    if content.birth_date:
        patient["birthDate"] = content.birth_date.isoformat()

    observations = [(urn(f"observation-{i}"), item) for i, item in enumerate(_observations(content, patient_reference))]
    medications = [
        (
            urn(f"medication-{i}"),
            {
                "resourceType": "MedicationStatement",
                "status": "unknown",
                "medicationCodeableConcept": {"text": item.name},
                "subject": {"reference": patient_reference},
                "informationSource": {"reference": patient_reference},
                "dosage": [{"text": f"{item.dose}; {', '.join(t.strftime('%H:%M') for t in item.reminder_times)} Uhr"}],
            },
        )
        for i, item in enumerate(content.medications)
    ]
    created = content.generated_at.isoformat(timespec="seconds")
    narrative = "".join(f"<p>{escape(line)}</p>" for line in [NOTICE, *clinical_summary(content)])
    section = {
        "title": "Zusammenfassung",
        "text": {"status": "generated", "div": f'<div xmlns="http://www.w3.org/1999/xhtml">{narrative}</div>'},
    }
    if entries := [{"reference": url} for url, _ in [*observations, *medications]]:
        section["entry"] = entries
    composition = {
        "resourceType": "Composition",
        "status": "preliminary",
        "type": {"text": "Patientenberichtete Messwerte"},
        "subject": {"reference": patient_reference},
        "date": created,
        "author": [{"reference": patient_reference}],
        "title": "Gesundheitsbericht",
        "section": [section],
    }
    resources = [(urn("composition"), composition), (patient_reference, patient), *observations, *medications]
    return {
        "resourceType": "Bundle",
        "type": "document",
        "identifier": {"system": "urn:ietf:rfc:3986", "value": f"urn:uuid:{report_id}"},
        "timestamp": created,
        "entry": [{"fullUrl": url, "resource": resource} for url, resource in resources],
    }


def _fonts() -> tuple[str, str]:
    for regular, bold, folder in FONTS:
        if (Path(folder) / regular).is_file():
            if "report" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("report", str(Path(folder) / regular)))
                pdfmetrics.registerFont(TTFont("report-bold", str(Path(folder) / bold)))
            return "report", "report-bold"
    raise RuntimeError("no font with Turkish and German characters is installed")


def _describe(item) -> str:
    if isinstance(item, BloodPressure):
        pulse = f", Puls {item.pulse}/min" if item.pulse is not None else ""
        return f"Blutdruck {item.systolic}/{item.diastolic} mmHg{pulse}"
    if isinstance(item, BloodGlucose):
        return f"Blutzucker {item.mg_dl} mg/dl{' (nüchtern)' if item.fasting else ''}"
    coded = ", ".join(SYMPTOM_TERMS[code][2] for code in item.codes)
    return f"Beschwerde{f': {coded}' if coded else ''} – Originalwortlaut: „{item.text}“"


def german_pdf(content: ReportContent, period_start, period_end) -> bytes:
    regular, bold = _fonts()
    body = ParagraphStyle("body", fontName=regular, fontSize=10, leading=14, spaceAfter=3)
    title = ParagraphStyle("title", parent=body, fontName=bold, fontSize=17, leading=22, spaceAfter=8)
    heading = ParagraphStyle("heading", parent=body, fontName=bold, fontSize=12, spaceBefore=10, spaceAfter=5)
    small = ParagraphStyle("small", parent=body, fontSize=8.5, leading=11, textColor=colors.HexColor("#444444"))

    def text(value: str, style=body) -> Paragraph:
        return Paragraph(escape(value), style)

    def table(rows: list[list[str]], widths: list[float]) -> Table:
        cells = [[text(cell) for cell in row] for row in rows]
        result = Table(cells, colWidths=widths, repeatRows=1)
        result.setStyle(
            TableStyle(
                [
                    ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.lightgrey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        return result

    zone = ZoneInfo(content.timezone)
    story = [text("Gesundheitsbericht – patientenberichtete Werte", title), text(f"Patient/in: {content.patient_name}")]
    if content.birth_date:
        story.append(text(f"Geburtsdatum: {_date(content.birth_date)}"))
    story += [
        text(f"Zeitraum: {_date(period_start)} – {_date(period_end)} (Zeitzone {content.timezone})"),
        text(f"Erstellt: {_date(content.generated_at.astimezone(zone))}"),
        text(NOTICE, small),
        text("Zusammenfassung", heading),
        *[text(line) for line in clinical_summary(content)],
        text("Medikamente laut Patientenangabe", heading),
    ]
    if content.medications:
        rows = [["Medikament", "Dosis", "Uhrzeiten"]] + [
            [item.name, item.dose, ", ".join(t.strftime("%H:%M") for t in item.reminder_times)]
            for item in content.medications
        ]
        story.append(table(rows, [80 * mm, 55 * mm, 39 * mm]))
    else:
        story.append(text("Keine Angaben."))
    story.append(text("Einzelwerte", heading))
    if content.readings:
        rows = [["Zeitpunkt", "Eintrag"]] + [
            [_moment(item, zone), _describe(item.measurement)] for item in content.readings
        ]
        story.append(table(rows, [34 * mm, 140 * mm]))
    else:
        story.append(text("Keine Angaben."))
    story.append(
        text(f"Freitexte sind nicht übersetzt. Sprache der Patientin/des Patienten: {LANGUAGES[content.patient_language]}.", small)
    )

    def footer(canvas, document) -> None:
        canvas.setFont(regular, 8)
        canvas.drawString(18 * mm, 10 * mm, "Vertraulich – enthält Gesundheitsdaten")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Seite {document.page}")

    output = io.BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
        title="Gesundheitsbericht",
    )
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()
