import json
import uuid

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import delete, select

from app.api.deps import CurrentUser, Db, Vault
from app.models import AuditEvent, MedicalReport
from app.schemas.api import NewReport, ReportInfo, ReportOut
from app.schemas.sensitive import ReportContent
from app.services import fhir_exporter, reports

router = APIRouter(prefix="/reports", tags=["reports"])


def _info(row: MedicalReport) -> dict:
    return {
        "id": row.id,
        "period_start": row.period_start,
        "period_end": row.period_end,
        "created_at": row.created_at,
    }


@router.post("", status_code=201)
def create(data: NewReport, db: Db, vault: Vault) -> ReportOut:
    try:
        row, content = reports.create_report(db, vault, data.period_start, data.period_end, data.language)
    except reports.TooManyReadings:
        raise HTTPException(422, "too many readings, choose a shorter period") from None
    db.add(AuditEvent(subject_id=vault.user_id, action="medical_reports.created"))
    return ReportOut(**_info(row), content=content)


@router.get("")
def index(db: Db, user_id: CurrentUser) -> list[ReportInfo]:
    rows = db.scalars(
        select(MedicalReport)
        .where(MedicalReport.user_id == user_id)
        .order_by(MedicalReport.created_at.desc(), MedicalReport.id)
        .limit(50)
    )
    return [ReportInfo(**_info(row)) for row in rows]


def _load(db: Db, vault: Vault, report_id: uuid.UUID) -> tuple[MedicalReport, ReportContent]:
    row = db.scalar(
        select(MedicalReport).where(MedicalReport.id == report_id, MedicalReport.user_id == vault.user_id)
    )
    if row is None:
        raise HTTPException(404, "not found")
    return row, vault.unseal(row.content_enc, ReportContent, MedicalReport.__tablename__, row.id)


def _download(data: bytes | str, media_type: str, row: MedicalReport, extension: str) -> Response:
    name = f"gesundheitsbericht_{row.period_start}_{row.period_end}.{extension}"
    headers = {"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"}
    return Response(data, media_type=media_type, headers=headers)


@router.get("/{report_id}")
def show(report_id: uuid.UUID, db: Db, vault: Vault) -> ReportOut:
    row, content = _load(db, vault, report_id)
    db.add(AuditEvent(subject_id=vault.user_id, action="medical_reports.read"))
    return ReportOut(**_info(row), content=content)


@router.get("/{report_id}/pdf", response_class=Response)
def pdf(report_id: uuid.UUID, db: Db, vault: Vault) -> Response:
    row, content = _load(db, vault, report_id)
    db.add(AuditEvent(subject_id=vault.user_id, action="medical_reports.exported_pdf"))
    data = fhir_exporter.german_pdf(content, row.period_start, row.period_end)
    return _download(data, "application/pdf", row, "pdf")


@router.get("/{report_id}/fhir", response_class=Response)
def fhir(report_id: uuid.UUID, db: Db, vault: Vault) -> Response:
    row, content = _load(db, vault, report_id)
    db.add(AuditEvent(subject_id=vault.user_id, action="medical_reports.exported_fhir"))
    data = json.dumps(fhir_exporter.fhir_bundle(content, row.id), ensure_ascii=False)
    return _download(data, "application/fhir+json", row, "json")


@router.delete("/{report_id}", status_code=204)
def remove(report_id: uuid.UUID, db: Db, user_id: CurrentUser) -> None:
    deleted = db.scalar(
        delete(MedicalReport)
        .where(MedicalReport.id == report_id, MedicalReport.user_id == user_id)
        .returning(MedicalReport.id)
    )
    if deleted is None:
        raise HTTPException(404, "not found")
    db.add(AuditEvent(subject_id=user_id, action="medical_reports.deleted"))
