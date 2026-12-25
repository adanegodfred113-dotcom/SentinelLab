"""Analytics aggregation endpoints powered by real SQLite data."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.auth import require_access
from app.core.database import get_db
from app.models.entities import (
    Device,
    DiagnosticResult,
    SecurityEvent,
    SensorReading,
)

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/overview")
def analytics_overview(request: Request, hours: int = 24, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    safe_hours = max(1, min(720, hours))
    since = datetime.now(timezone.utc) - timedelta(hours=safe_hours)

    events = db.query(SecurityEvent).filter(SecurityEvent.timestamp >= since).all()
    sev_counts = {"INFO": 0, "LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    src_counts = {"LIVE": 0, "SIMULATED": 0, "TEST": 0}
    cat_counts: dict[str, int] = {}

    for ev in events:
        if ev.severity in sev_counts:
            sev_counts[ev.severity] += 1
        src_counts[ev.source] = src_counts.get(ev.source, 0) + 1
        cat_counts[ev.category] = cat_counts.get(ev.category, 0) + 1

    # Hourly latency averages from real diagnostics
    diag_rows = (
        db.query(DiagnosticResult)
        .filter(DiagnosticResult.executed_at >= since, DiagnosticResult.latency_ms.isnot(None))
        .order_by(DiagnosticResult.executed_at.asc())
        .limit(60)
        .all()
    )
    latency_series = [
        {
            "time": d.executed_at.strftime("%H:%M:%S"),
            "target": d.target,
            "type": d.check_type,
            "latency_ms": round(d.latency_ms, 2) if d.latency_ms is not None else None,
        }
        for d in diag_rows
    ]

    # Temperature & humidity trends (SIMULATED)
    temp_rows = (
        db.query(SensorReading)
        .filter(SensorReading.metric == "temperature", SensorReading.recorded_at >= since)
        .order_by(SensorReading.recorded_at.desc())
        .limit(40)
        .all()
    )
    hum_rows = (
        db.query(SensorReading)
        .filter(SensorReading.metric == "humidity", SensorReading.recorded_at >= since)
        .order_by(SensorReading.recorded_at.desc())
        .limit(40)
        .all()
    )
    sensor_series: list[dict] = []
    temp_rev = list(reversed(temp_rows))
    hum_rev = list(reversed(hum_rows))
    for idx, t in enumerate(temp_rev):
        entry = {
            "time": t.recorded_at.strftime("%H:%M:%S"),
            "temperature": t.value,
            "humidity": hum_rev[idx].value if idx < len(hum_rev) else None,
        }
        sensor_series.append(entry)

    device_by_source = (
        db.query(Device.source, func.count(Device.id)).group_by(Device.source).all()
    )
    anomaly_count = db.query(SensorReading).filter(SensorReading.is_anomaly.is_(True), SensorReading.recorded_at >= since).count()

    return {
        "period_hours": safe_hours,
        "total_events": len(events),
        "anomaly_readings": anomaly_count,
        "severity_distribution": [{"name": k, "value": v} for k, v in sev_counts.items()],
        "source_distribution": [{"name": k, "value": v} for k, v in src_counts.items()],
        "category_distribution": [{"name": k, "value": v} for k, v in sorted(cat_counts.items(), key=lambda x: -x[1])],
        "devices_by_source": [{"name": s, "value": c} for s, c in device_by_source],
        "latency_series": latency_series,
        "sensor_series": sensor_series,
    }
