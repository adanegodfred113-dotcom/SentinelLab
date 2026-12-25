"""Settings, database backup, and application metadata routes."""

from __future__ import annotations

import json
import platform
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.auth import is_local_request, require_access
from app.core.config import settings
from app.core.database import backup_database, get_db
from app.models.entities import AppSetting
from app.schemas.schemas import SettingsBulkUpdateRequest, SettingUpdateRequest

router = APIRouter(prefix="/api/settings", tags=["Settings"])

INTERNAL_PREFIX = "_auth_"


@router.get("")
def list_settings(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    rows = db.query(AppSetting).order_by(AppSetting.category.asc(), AppSetting.key.asc()).all()
    items = []
    values: dict = {}
    for row in rows:
        if row.key.startswith(INTERNAL_PREFIX):
            continue
        try:
            val = json.loads(row.value_json)
        except json.JSONDecodeError:
            val = row.value_json
        items.append(
            {
                "key": row.key,
                "value": val,
                "category": row.category,
                "description": row.description,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
        )
        values[row.key] = val
    return {"items": items, "values": values}


@router.put("/{key}")
def update_setting(
    key: str,
    payload: SettingUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    require_access(request, db)
    if key.startswith(INTERNAL_PREFIX):
        raise HTTPException(status_code=403, detail="Internal authentication keys cannot be modified here.")
    row = db.get(AppSetting, key)
    if not row:
        raise HTTPException(status_code=404, detail=f"Unknown setting key: {key}")
    row.value_json = json.dumps(payload.value)
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"key": key, "value": payload.value, "updated": True}


@router.post("/bulk")
def bulk_update_settings(
    payload: SettingsBulkUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    require_access(request, db)
    updated: list[str] = []
    now = datetime.now(timezone.utc)
    for key, val in payload.updates.items():
        if key.startswith(INTERNAL_PREFIX):
            continue
        row = db.get(AppSetting, key)
        if row:
            row.value_json = json.dumps(val)
            row.updated_at = now
            updated.append(key)
    db.commit()
    return {"updated_keys": updated, "count": len(updated)}


@router.post("/backup")
def create_backup(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    if not is_local_request(request):
        raise HTTPException(status_code=403, detail="Database backup can only be triggered from the local laptop.")
    dest = backup_database()
    return {
        "created": True,
        "filename": dest.name,
        "path": str(dest),
        "size_bytes": dest.stat().st_size if dest.exists() else 0,
    }


@router.get("/backups")
def list_backups(request: Request, db: Session = Depends(get_db)) -> list[dict]:
    require_access(request, db)
    bdir = settings.backups_dir
    files = sorted(bdir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {
            "filename": p.name,
            "size_bytes": p.stat().st_size,
            "modified_at": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat(),
        }
        for p in files
    ]


@router.get("/about")
def about_app() -> dict:
    db_path = settings.resolved_db_path
    return {
        "name": settings.app_name,
        "subtitle": "Intelligent Cybersecurity, Network Monitoring & Virtual Electronics Simulation Platform",
        "version": settings.app_version,
        "environment": settings.env,
        "python_version": platform.python_version(),
        "os": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
        "db_path": str(db_path),
        "db_size_kb": round(Path(db_path).stat().st_size / 1024.0, 1) if Path(db_path).exists() else 0.0,
    }
