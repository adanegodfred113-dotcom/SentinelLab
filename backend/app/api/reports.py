"""Downloadable report management routes (PDF, CSV, JSON)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.auth import require_access
from app.core.database import get_db
from app.models.entities import ReportRecord
from app.reporting.generator import generate_report
from app.schemas.schemas import ReportCreateRequest

router = APIRouter(prefix="/api/reports", tags=["Reports"])

MEDIA_TYPES = {
    "PDF": "application/pdf",
    "CSV": "text/csv; charset=utf-8",
    "JSON": "application/json",
}


def _serialize_report(rec: ReportRecord) -> dict:
    try:
        summary = json.loads(rec.summary_json) if rec.summary_json else {}
    except json.JSONDecodeError:
        summary = {}
    return {
        "id": rec.id,
        "title": rec.title,
        "format": rec.format,
        "period_hours": rec.period_hours,
        "size_bytes": rec.size_bytes,
        "summary": summary,
        "created_at": rec.created_at.isoformat() if rec.created_at else None,
        "file_exists": Path(rec.file_path).exists(),
    }


@router.get("")
def list_reports(request: Request, db: Session = Depends(get_db)) -> list[dict]:
    require_access(request, db)
    rows = db.query(ReportRecord).order_by(ReportRecord.created_at.desc()).limit(50).all()
    return [_serialize_report(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_report(payload: ReportCreateRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    rec = generate_report(db, title=payload.title.strip(), fmt=payload.format, period_hours=payload.period_hours)
    return _serialize_report(rec)


@router.get("/{report_id}/download")
def download_report(report_id: str, request: Request, db: Session = Depends(get_db)) -> FileResponse:
    require_access(request, db)
    rec = db.get(ReportRecord, report_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Report not found.")
    path = Path(rec.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Report file is missing on disk.")
    return FileResponse(
        path=str(path),
        filename=path.name,
        media_type=MEDIA_TYPES.get(rec.format, "application/octet-stream"),
    )


@router.delete("/{report_id}")
def delete_report(report_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    rec = db.get(ReportRecord, report_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Report not found.")
    path = Path(rec.file_path)
    if path.exists():
        try:
            path.unlink()
        except OSError:
            pass
    db.delete(rec)
    db.commit()
    return {"deleted": True, "id": report_id}
