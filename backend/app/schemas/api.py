import re
import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.schemas.sensitive import ContactDetails, Measurement, MedicationDetails, ReportContent


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Registration(Input):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    birth_date: date | None = None
    language: Literal["tr", "de", "en"] = "de"
    accept_health_data_processing: Literal[True]
    policy_version: str = Field(max_length=32)


class Login(Input):
    email: EmailStr
    password: str = Field(max_length=128)


class PasswordConfirmation(Input):
    password: str = Field(max_length=128)


class ConsentGrant(Input):
    accept_health_data_processing: Literal[True]
    policy_version: str = Field(max_length=32)


class NewHealthLog(Input):
    recorded_at: AwareDatetime
    measurement: Measurement


class HealthLogOut(NewHealthLog):
    id: uuid.UUID
    alert_id: uuid.UUID | None = None


class NewMedication(Input):
    details: MedicationDetails
    reminder_times: list[time] = Field(min_length=1, max_length=12)
    starts_on: date
    ends_on: date | None = None

    @model_validator(mode="after")
    def valid_schedule(self) -> "NewMedication":
        if self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("ends_on must not precede starts_on")
        if any(item.tzinfo for item in self.reminder_times):
            raise ValueError("reminder_times are local times without an offset")
        return self


class MedicationOut(NewMedication):
    id: uuid.UUID


class NewContact(Input):
    details: ContactDetails
    priority: int = Field(default=1, ge=1, le=10)

    @field_validator("details")
    @classmethod
    def dialable_phone(cls, details: ContactDetails) -> ContactDetails:
        if not re.fullmatch(r"\+?[0-9][0-9 ()/-]{4,24}", details.phone):
            raise ValueError("the phone number cannot be dialled")
        if details.email and not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", details.email):
            raise ValueError("the e-mail address is not valid")
        if details.telegram_chat_id and not re.fullmatch(r"-?[0-9]{3,20}", details.telegram_chat_id):
            raise ValueError("the Telegram chat id is a number")
        return details


class ContactOut(NewContact):
    id: uuid.UUID


class NewReport(Input):
    period_start: date
    period_end: date
    language: Literal["tr", "de", "en"] = "de"

    @model_validator(mode="after")
    def valid_period(self) -> "NewReport":
        if not 0 <= (self.period_end - self.period_start).days <= 366:
            raise ValueError("the period must cover between 1 and 367 days")
        return self


class ReportInfo(BaseModel):
    id: uuid.UUID
    period_start: date
    period_end: date
    created_at: datetime


class ReportOut(ReportInfo):
    content: ReportContent
