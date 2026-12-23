import type { Measurement } from "./api";
import type { Language } from "./text";

type Spread = { average: number; minimum: number; maximum: number };
type Glucose = { count: number; mg_dl: Spread } | null;

export type ReportInfo = { id: string; period_start: string; period_end: string; created_at: string };

export type Report = ReportInfo & {
  content: {
    language: Language;
    patient_language: Language;
    timezone: string;
    generated_at: string;
    patient_name: string;
    birth_date: string | null;
    pressure: { count: number; systolic: Spread; diastolic: Spread; pulse: Spread | null } | null;
    glucose_fasting: Glucose;
    glucose_other: Glucose;
    medications: {
      name: string;
      dose: string;
      instructions: string;
      reminder_times: string[];
      starts_on: string;
      ends_on: string | null;
    }[];
    readings: { recorded_at: string; measurement: Measurement }[];
  };
};

const de = {
  title: "Verlaufsbericht für die Arztpraxis",
  patient: "Patient/in",
  birth: "Geburtsdatum",
  period: "Zeitraum",
  generated: "Erstellt am",
  disclaimer:
    "Die Angaben wurden von der Patientin bzw. dem Patienten selbst erfasst, teils per Spracheingabe. Sie sind nicht ärztlich geprüft und enthalten keine medizinische Bewertung.",
  summary: "Zusammenfassung",
  value: "Messgröße",
  count: "Anzahl",
  average: "Mittelwert",
  range: "Min – Max",
  systolic: "Blutdruck systolisch (mmHg)",
  diastolic: "Blutdruck diastolisch (mmHg)",
  pulse: "Puls (/min)",
  fasting: "Blutzucker nüchtern (mg/dl)",
  other: "Blutzucker, nicht nüchtern (mg/dl)",
  medications: "Medikamente laut Eingabe",
  none: "Keine Einträge.",
  readings: "Einzelwerte",
  time: "Zeitpunkt",
  entry: "Eintrag",
  symptom: "Beschwerden",
  pressure: "Blutdruck",
  glucose: "Blutzucker",
  fastingShort: "nüchtern",
  original: "Beschwerden sind im Originalwortlaut wiedergegeben. Sprache der Patientin bzw. des Patienten:",
  languages: { de: "Deutsch", tr: "Türkisch", en: "Englisch" },
};

type Labels = typeof de;

const tr: Labels = {
  title: "Doktor için takip raporu",
  patient: "Hasta",
  birth: "Doğum tarihi",
  period: "Dönem",
  generated: "Oluşturulma",
  disclaimer:
    "Bilgiler hastanın kendisi tarafından, kısmen sesle girilmiştir. Hekim tarafından doğrulanmamıştır ve tıbbi değerlendirme içermez.",
  summary: "Özet",
  value: "Ölçüm",
  count: "Adet",
  average: "Ortalama",
  range: "En düşük – en yüksek",
  systolic: "Büyük tansiyon (mmHg)",
  diastolic: "Küçük tansiyon (mmHg)",
  pulse: "Nabız (/dk)",
  fasting: "Açlık kan şekeri (mg/dl)",
  other: "Tokluk / diğer kan şekeri (mg/dl)",
  medications: "Girilen ilaçlar",
  none: "Kayıt yok.",
  readings: "Tüm kayıtlar",
  time: "Zaman",
  entry: "Kayıt",
  symptom: "Şikâyet",
  pressure: "Tansiyon",
  glucose: "Kan şekeri",
  fastingShort: "aç karnına",
  original: "Şikâyetler hastanın kendi sözleriyle verilmiştir. Hastanın dili:",
  languages: { de: "Almanca", tr: "Türkçe", en: "İngilizce" },
};

const en: Labels = {
  title: "Health record for your doctor",
  patient: "Patient",
  birth: "Date of birth",
  period: "Period",
  generated: "Created",
  disclaimer:
    "The entries were recorded by the patient, partly by voice. They have not been verified by a clinician and contain no medical assessment.",
  summary: "Summary",
  value: "Measure",
  count: "Count",
  average: "Average",
  range: "Min – max",
  systolic: "Systolic pressure (mmHg)",
  diastolic: "Diastolic pressure (mmHg)",
  pulse: "Pulse (/min)",
  fasting: "Fasting blood sugar (mg/dl)",
  other: "Non-fasting blood sugar (mg/dl)",
  medications: "Medication as entered",
  none: "No entries.",
  readings: "All entries",
  time: "Time",
  entry: "Entry",
  symptom: "Symptoms",
  pressure: "Blood pressure",
  glucose: "Blood sugar",
  fastingShort: "fasting",
  original: "Symptoms are quoted in the patient's own words. Patient language:",
  languages: { de: "German", tr: "Turkish", en: "English" },
};

export const REPORT_LABELS: Record<Language, Labels> = { de, tr, en };
