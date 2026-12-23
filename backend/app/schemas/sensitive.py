from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Sensitive(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Profile(Sensitive):
    email: str
    full_name: str
    birth_date: date | None = None
    conditions: list[str] = []


class MedicationDetails(Sensitive):
    name: str
    dose: str
    instructions: str = ""


class ContactDetails(Sensitive):
    name: str
    phone: str
    relation: str
    email: str = ""
    telegram_chat_id: str = ""


class BloodPressure(Sensitive):
    kind: Literal["blood_pressure"] = "blood_pressure"
    systolic: int = Field(ge=40, le=300)
    diastolic: int = Field(ge=20, le=200)
    pulse: int | None = Field(default=None, ge=20, le=300)

    @model_validator(mode="after")
    def systolic_above_diastolic(self) -> "BloodPressure":
        if self.systolic <= self.diastolic:
            raise ValueError("systolic must exceed diastolic")
        return self


class BloodGlucose(Sensitive):
    kind: Literal["blood_glucose"] = "blood_glucose"
    mg_dl: int = Field(ge=10, le=1000)
    fasting: bool = False


class SymptomNote(Sensitive):
    kind: Literal["symptom"] = "symptom"
    text: str = Field(min_length=1, max_length=4000)
    codes: list[str] = []


Measurement = Annotated[BloodPressure | BloodGlucose | SymptomNote, Field(discriminator="kind")]


class Spread(Sensitive):
    average: int
    minimum: int
    maximum: int


class PressureSummary(Sensitive):
    count: int
    systolic: Spread
    diastolic: Spread
    pulse: Spread | None = None


class GlucoseSummary(Sensitive):
    count: int
    mg_dl: Spread


class ReportReading(Sensitive):
    recorded_at: datetime
    measurement: Measurement


class ReportMedication(MedicationDetails):
    reminder_times: list[time]
    starts_on: date
    ends_on: date | None = None


class ReportContent(Sensitive):
    language: Literal["tr", "de", "en"]
    patient_language: Literal["tr", "de", "en"]
    timezone: str
    generated_at: datetime
    patient_name: str
    birth_date: date | None = None
    pressure: PressureSummary | None = None
    glucose_fasting: GlucoseSummary | None = None
    glucose_other: GlucoseSummary | None = None
    medications: list[ReportMedication]
    readings: list[ReportReading]


class PushKeys(Sensitive):
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class PushTarget(Sensitive):
    model_config = ConfigDict(extra="ignore", hide_input_in_errors=True)

    endpoint: str = Field(max_length=2048)
    keys: PushKeys


class AlertPayload(Sensitive):
    readings: list[ReportReading] = []
    missed: list[datetime] = []
