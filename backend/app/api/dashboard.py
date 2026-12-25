"""Dashboard aggregation endpoint backed by real SQLite & OS telemetry."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.auth import require_access
from app.core.config import settings
from app.core.database import get_db
from app.core.ws_manager import ws_manager
from app.models.entities import (
    Device,
    DiagnosticResult,
    SecurityEvent,
    SimulationSession,
)
from app.network.monitor import get_default_gateway_and_dns, get_primary_local_ip, get_system_metrics, subnet_scanner
from app.security.detection import serialize_event
from app.simulation.engine import simulation_engine

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)

    sys_metrics = get_system_metrics()
    local_ip = get_primary_local_ip()
    gateway, dns_servers = get_default_gateway_and_dns()

    live_devices = db.query(Device).filter_by(is_virtual=False).count()
    sim_devices = db.query(Device).filter_by(is_virtual=True).count()
    active_sim_devices = db.query(Device).filter_by(is_virtual=True, status="ONLINE").count()
    alert_sim_devices = db.query(Device).filter_by(is_virtual=True, status="ALERT").count()

    total_events = db.query(SecurityEvent).count()
    open_events = db.query(SecurityEvent).filter_by(status="OPEN").count()
    critical_alerts = (
        db.query(SecurityEvent)
        .filter(SecurityEvent.severity.in_(["CRITICAL", "HIGH"]), SecurityEvent.status == "OPEN")
        .count()
    )
    live_events_count = db.query(SecurityEvent).filter_by(source="LIVE").count()
    sim_events_count = db.query(SecurityEvent).filter_by(source="SIMULATED").count()

    # Latest measured latency from real diagnostic results
    latest_diag = (
        db.query(DiagnosticResult)
        .filter(DiagnosticResult.latency_ms.isnot(None))
        .order_by(DiagnosticResult.executed_at.desc())
        .first()
    )

    # Device status distribution
    status_rows = db.query(Device.status, func.count(Device.id)).group_by(Device.status).all()
    device_status_distribution = [{"status": s, "count": c} for s, c in status_rows]

    # Severity distribution
    sev_rows = db.query(SecurityEvent.severity, func.count(SecurityEvent.id)).group_by(SecurityEvent.severity).all()
    sev_map = {"INFO": 0, "LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    for sev, cnt in sev_rows:
        sev_map[sev] = cnt

    # Event trends over last 12 hours (bucketed by hour)
    now = datetime.now(timezone.utc)
    buckets: dict[str, dict[str, int]] = {}
    for offset in range(11, -1, -1):
        hr = (now - timedelta(hours=offset)).strftime("%H:00")
        buckets[hr] = {"LIVE": 0, "SIMULATED": 0, "TEST": 0}

    since_12h = now - timedelta(hours=12)
    trend_events = db.query(SecurityEvent).filter(SecurityEvent.timestamp >= since_12h).all()
    for ev in trend_events:
        ev_ts = ev.timestamp if ev.timestamp.tzinfo else ev.timestamp.replace(tzinfo=timezone.utc)
        hr = ev_ts.strftime("%H:00")
        if hr in buckets:
            buckets[hr][ev.source] = buckets[hr].get(ev.source, 0) + 1

    event_trends = [{"hour": h, **counts} for h, counts in buckets.items()]

    recent_events = [
        serialize_event(e)
        for e in db.query(SecurityEvent).order_by(SecurityEvent.timestamp.desc()).limit(8).all()
    ]

    latest_session = db.query(SimulationSession).order_by(SimulationSession.started_at.desc()).first()

    return {
        "app_name": settings.app_name,
        "app_version": settings.app_version,
        "network": {
            "connected": local_ip is not None,
            "local_ip": local_ip,
            "gateway": gateway,
            "dns_servers": dns_servers,
            "latency_ms": round(latest_diag.latency_ms, 2) if latest_diag and latest_diag.latency_ms is not None else None,
            "latency_target": latest_diag.target if latest_diag else None,
            "scanner_status": subnet_scanner.status,
            "source": "LIVE",
        },
        "monitoring": {
            "status": "ACTIVE",
            "ws_clients": ws_manager.client_count,
            "simulation_status": simulation_engine.status,
            "simulation_ticks": simulation_engine.tick_count,
        },
        "counts": {
            "discovered_devices": live_devices,
            "simulated_devices": sim_devices,
            "active_simulated_devices": active_sim_devices,
            "alert_simulated_devices": alert_sim_devices,
            "total_security_events": total_events,
            "open_security_events": open_events,
            "critical_high_open": critical_alerts,
            "live_events": live_events_count,
            "simulated_events": sim_events_count,
        },
        "system": sys_metrics,
        "device_status_distribution": device_status_distribution,
        "severity_distribution": [{"severity": k, "count": v} for k, v in sev_map.items()],
        "event_trends": event_trends,
        "recent_events": recent_events,
        "latest_session": {
            "name": latest_session.name,
            "mode": latest_session.mode,
            "status": latest_session.status,
            "events_generated": latest_session.events_generated,
            "alerts_triggered": latest_session.alerts_triggered,
        }
        if latest_session
        else None,
    }
