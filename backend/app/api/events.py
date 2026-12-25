"""Security event logs & alert lifecycle management routes."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.auth import require_access
from app.core.database import get_db
from app.models.entities import SecurityEvent
from app.schemas.schemas import AlertStatusUpdateRequest
from app.security.detection import serialize_event

router = APIRouter(prefix="/api/events", tags=["Events"])


@router.get("")
def list_events(
    request: Request,
    severity: str | None = None,
    source: str | None = None,
    status: str | None = None,
    category: str | None = None,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict:
    require_access(request, db)
    q = db.query(SecurityEvent)
    if severity:
        q = q.filter(SecurityEvent.severity == severity.upper())
    if source:
        q = q.filter(SecurityEvent.source == source.upper())
    if status:
        q = q.filter(SecurityEvent.status == status.upper())
    if category:
        q = q.filter(SecurityEvent.category == category.upper())
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                SecurityEvent.title.ilike(term),
                SecurityEvent.description.ilike(term),
                SecurityEvent.event_code.ilike(term),
                SecurityEvent.detection_rule_code.ilike(term),
            )
        )
    total = q.count()
    items = (
        q.order_by(SecurityEvent.timestamp.desc())
        .offset(max(0, offset))
        .limit(max(1, min(300, limit)))
        .all()
    )
    return {
        "total": total,
        "items": [serialize_event(ev) for ev in items],
    }


@router.get("/{event_id}")
def get_event(event_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    ev = db.get(SecurityEvent, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    return serialize_event(ev)


@router.patch("/{event_id}/status")
def update_event_status(
    event_id: str,
    payload: AlertStatusUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    require_access(request, db)
    ev = db.get(SecurityEvent, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    now = datetime.now(timezone.utc)
    ev.status = payload.status
    if payload.status == "ACKNOWLEDGED":
        ev.acknowledged_at = now
    elif payload.status == "RESOLVED":
        ev.acknowledged_at = ev.acknowledged_at or now
        ev.resolved_at = now
    elif payload.status == "OPEN":
        ev.resolved_at = None
    db.commit()
    db.refresh(ev)
    return serialize_event(ev)


@router.delete("/{event_id}")
def delete_event(event_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    ev = db.get(SecurityEvent, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    db.delete(ev)
    db.commit()
    return {"deleted": True, "id": event_id}
