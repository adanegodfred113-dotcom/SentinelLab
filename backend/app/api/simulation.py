"""Virtual Electronics & IoT Lab simulation control API."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.devices import serialize_device
from app.core.auth import require_access
from app.core.database import get_db
from app.core.ws_manager import ws_manager
from app.models.entities import Device, SensorReading, SimulationSession
from app.schemas.schemas import SensorOverrideRequest
from app.simulation.engine import simulation_engine

router = APIRouter(prefix="/api/simulation", tags=["Simulation"])


@router.get("/status")
def simulation_status(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    devices = db.query(Device).filter_by(is_virtual=True).order_by(Device.created_at.asc()).all()
    summary = simulation_engine.get_state_summary(db)
    summary["devices"] = [serialize_device(d) for d in devices]
    return summary


@router.post("/start")
def start_simulation(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    return simulation_engine.start(db)


@router.post("/pause")
def pause_simulation(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    return simulation_engine.pause(db)


@router.post("/stop")
def stop_simulation(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    return simulation_engine.stop(db)


@router.post("/step")
async def step_simulation(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    snapshot = simulation_engine.step(db)
    await ws_manager.broadcast("simulation_tick", snapshot)
    for alert in snapshot.get("alerts", []):
        await ws_manager.broadcast("security_event", alert)
    return snapshot


@router.post("/devices/{device_id}/override")
async def override_sensor(
    device_id: str,
    payload: SensorOverrideRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    require_access(request, db)
    device = db.get(Device, device_id)
    if not device or not device.is_virtual:
        raise HTTPException(status_code=404, detail="Virtual IoT device not found.")
    result = simulation_engine.apply_override(
        db,
        device,
        value=payload.value,
        state=payload.state,
        anomaly=payload.anomaly,
        clear_override=payload.clear_override,
    )
    if result.get("alert"):
        await ws_manager.broadcast("security_event", result["alert"])
    return result


@router.get("/readings")
def recent_readings(
    request: Request,
    device_id: str | None = None,
    limit: int = 80,
    db: Session = Depends(get_db),
) -> list[dict]:
    require_access(request, db)
    q = db.query(SensorReading)
    if device_id:
        q = q.filter_by(device_id=device_id)
    rows = q.order_by(SensorReading.recorded_at.desc()).limit(max(1, min(300, limit))).all()
    return [
        {
            "id": r.id,
            "device_id": r.device_id,
            "metric": r.metric,
            "value": r.value,
            "unit": r.unit,
            "status": r.status,
            "is_anomaly": r.is_anomaly,
            "source": r.source,
            "recorded_at": r.recorded_at.isoformat(),
        }
        for r in reversed(rows)
    ]


@router.get("/sessions")
def list_sessions(request: Request, limit: int = 20, db: Session = Depends(get_db)) -> list[dict]:
    require_access(request, db)
    rows = (
        db.query(SimulationSession)
        .order_by(SimulationSession.started_at.desc())
        .limit(max(1, min(100, limit)))
        .all()
    )
    out = []
    for s in rows:
        try:
            summary = json.loads(s.summary_json) if s.summary_json else {}
        except json.JSONDecodeError:
            summary = {}
        out.append(
            {
                "id": s.id,
                "name": s.name,
                "mode": s.mode,
                "status": s.status,
                "events_generated": s.events_generated,
                "alerts_triggered": s.alerts_triggered,
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "stopped_at": s.stopped_at.isoformat() if s.stopped_at else None,
                "summary": summary,
            }
        )
    return out
