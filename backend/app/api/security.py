"""Security Center routes: detection rules, posture summary, and threat analysis."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.auth import require_access
from app.core.database import get_db
from app.models.entities import DetectionRule, SecurityEvent
from app.schemas.schemas import DetectionRuleUpdateRequest
from app.security.detection import serialize_event

router = APIRouter(prefix="/api/security", tags=["Security"])


def _serialize_rule(rule: DetectionRule) -> dict:
    return {
        "id": rule.id,
        "code": rule.code,
        "name": rule.name,
        "category": rule.category,
        "description": rule.description,
        "enabled": rule.enabled,
        "severity": rule.severity,
        "threshold_value": rule.threshold_value,
        "window_seconds": rule.window_seconds,
        "recommended_action": rule.recommended_action,
        "updated_at": rule.updated_at.isoformat() if rule.updated_at else None,
    }


@router.get("/overview")
def security_overview(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    rules = db.query(DetectionRule).order_by(DetectionRule.category.asc(), DetectionRule.code.asc()).all()
    open_by_sev = (
        db.query(SecurityEvent.severity, func.count(SecurityEvent.id))
        .filter_by(status="OPEN")
        .group_by(SecurityEvent.severity)
        .all()
    )
    sev_counts = {"INFO": 0, "LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    for sev, cnt in open_by_sev:
        sev_counts[sev] = cnt

    open_total = sum(sev_counts.values())
    acknowledged = db.query(SecurityEvent).filter_by(status="ACKNOWLEDGED").count()
    resolved = db.query(SecurityEvent).filter_by(status="RESOLVED").count()
    live_open = db.query(SecurityEvent).filter_by(source="LIVE", status="OPEN").count()
    sim_open = db.query(SecurityEvent).filter_by(source="SIMULATED", status="OPEN").count()

    # Compute transparent rule-based attention index (not a magic score).
    weighted_open = (
        sev_counts["CRITICAL"] * 20
        + sev_counts["HIGH"] * 12
        + sev_counts["MEDIUM"] * 6
        + sev_counts["LOW"] * 2
    )
    attention_score = max(0, 100 - min(100, weighted_open))

    return {
        "open_total": open_total,
        "acknowledged_total": acknowledged,
        "resolved_total": resolved,
        "live_open": live_open,
        "simulated_open": sim_open,
        "severity_open": sev_counts,
        "rules_enabled": sum(1 for r in rules if r.enabled),
        "rules_total": len(rules),
        "hygiene_index": attention_score,
        "rules": [_serialize_rule(r) for r in rules],
    }


@router.get("/rules")
def list_rules(request: Request, db: Session = Depends(get_db)) -> list[dict]:
    require_access(request, db)
    rules = db.query(DetectionRule).order_by(DetectionRule.category.asc(), DetectionRule.code.asc()).all()
    return [_serialize_rule(r) for r in rules]


@router.patch("/rules/{rule_id}")
def update_rule(
    rule_id: str,
    payload: DetectionRuleUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    require_access(request, db)
    rule = db.get(DetectionRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Detection rule not found.")
    if payload.enabled is not None:
        rule.enabled = payload.enabled
    if payload.severity is not None:
        rule.severity = payload.severity
    if payload.threshold_value is not None:
        rule.threshold_value = payload.threshold_value
    if payload.window_seconds is not None:
        rule.window_seconds = payload.window_seconds
    rule.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(rule)
    return _serialize_rule(rule)


@router.get("/threat-analysis")
def threat_analysis(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    cat_rows = (
        db.query(SecurityEvent.category, SecurityEvent.source, func.count(SecurityEvent.id))
        .group_by(SecurityEvent.category, SecurityEvent.source)
        .all()
    )
    categories: dict[str, dict[str, int]] = {}
    for cat, src, cnt in cat_rows:
        entry = categories.setdefault(cat, {"LIVE": 0, "SIMULATED": 0, "TEST": 0, "total": 0})
        entry[src] = entry.get(src, 0) + cnt
        entry["total"] += cnt

    top_rules = (
        db.query(SecurityEvent.detection_rule_code, func.count(SecurityEvent.id))
        .filter(SecurityEvent.detection_rule_code.isnot(None))
        .group_by(SecurityEvent.detection_rule_code)
        .order_by(func.count(SecurityEvent.id).desc())
        .limit(8)
        .all()
    )

    high_priority = (
        db.query(SecurityEvent)
        .filter(SecurityEvent.severity.in_(["CRITICAL", "HIGH"]))
        .order_by(SecurityEvent.timestamp.desc())
        .limit(12)
        .all()
    )

    return {
        "categories": [{"category": k, **v} for k, v in categories.items()],
        "top_rules": [{"rule_code": r or "UNSPECIFIED", "count": c} for r, c in top_rules],
        "high_priority_events": [serialize_event(e) for e in high_priority],
    }
