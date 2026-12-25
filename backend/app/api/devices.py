"""Device inventory routes for both discovered LIVE hosts and SIMULATED virtual IoT devices."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.auth import require_access
from app.core.database import get_db
from app.models.entities import Device, DeviceObservation, SensorReading
from app.schemas.schemas import DeviceCreateRequest, DeviceUpdateRequest
from app.simulation.engine import DEVICE_DEFAULTS

router = APIRouter(prefix="/api/devices", tags=["Devices"])


def serialize_device(dev: Device) -> dict:
    try:
        cfg = json.loads(dev.config_json) if dev.config_json else {}
    except json.JSONDecodeError:
        cfg = {}
    return {
        "id": dev.id,
        "name": dev.name,
        "device_type": dev.device_type,
        "source": dev.source,
        "is_virtual": dev.is_virtual,
        "status": dev.status,
        "ip_address": dev.ip_address,
        "mac_address": dev.mac_address,
        "hostname": dev.hostname,
        "vendor": dev.vendor,
        "config": cfg,
        "first_seen": dev.first_seen.isoformat() if dev.first_seen else None,
        "last_seen": dev.last_seen.isoformat() if dev.last_seen else None,
    }


@router.get("")
def list_devices(
    request: Request,
    source: str | None = None,
    is_virtual: bool | None = None,
    db: Session = Depends(get_db),
) -> list[dict]:
    require_access(request, db)
    q = db.query(Device)
    if source:
        q = q.filter_by(source=source.upper())
    if is_virtual is not None:
        q = q.filter_by(is_virtual=is_virtual)
    devices = q.order_by(Device.is_virtual.desc(), Device.last_seen.desc()).all()
    return [serialize_device(d) for d in devices]


@router.get("/{device_id}")
def get_device(device_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    dev = db.get(Device, device_id)
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found.")
    observations = (
        db.query(DeviceObservation)
        .filter_by(device_id=device_id)
        .order_by(DeviceObservation.observed_at.desc())
        .limit(20)
        .all()
    )
    readings = (
        db.query(SensorReading)
        .filter_by(device_id=device_id)
        .order_by(SensorReading.recorded_at.desc())
        .limit(30)
        .all()
    )
    data = serialize_device(dev)
    data["observations"] = [
        {
            "ip_address": o.ip_address,
            "mac_address": o.mac_address,
            "hostname": o.hostname,
            "latency_ms": o.latency_ms,
            "status": o.status,
            "source": o.source,
            "observed_at": o.observed_at.isoformat(),
        }
        for o in observations
    ]
    data["recent_readings"] = [
        {
            "metric": r.metric,
            "value": r.value,
            "unit": r.unit,
            "status": r.status,
            "is_anomaly": r.is_anomaly,
            "source": r.source,
            "recorded_at": r.recorded_at.isoformat(),
        }
        for r in reversed(readings)
    ]
    return data


@router.post("", status_code=status.HTTP_201_CREATED)
def create_virtual_device(
    payload: DeviceCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    require_access(request, db)
    defaults = dict(DEVICE_DEFAULTS.get(payload.device_type, {}))
    defaults.update(payload.config)
    count = db.query(Device).filter_by(is_virtual=True).count()
    ip_addr = payload.ip_address or f"10.200.0.{20 + count}"
    mac_addr = f"02:53:4C:00:{(count // 256):02X}:{(20 + count) % 256:02X}"
    dev = Device(
        name=payload.name.strip(),
        device_type=payload.device_type,
        source="SIMULATED",
        is_virtual=True,
        status="ONLINE",
        ip_address=ip_addr,
        mac_address=mac_addr,
        hostname=payload.hostname or f"sim-{payload.device_type.replace('_', '-')}-{count + 1}.lab",
        vendor="SentinelLab Virtual",
        config_json=json.dumps(defaults),
        first_seen=datetime.now(timezone.utc),
        last_seen=datetime.now(timezone.utc),
    )
    db.add(dev)
    db.commit()
    db.refresh(dev)
    return serialize_device(dev)


@router.patch("/{device_id}")
def update_device(
    device_id: str,
    payload: DeviceUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    require_access(request, db)
    dev = db.get(Device, device_id)
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found.")
    if payload.name is not None:
        dev.name = payload.name.strip()
    if payload.status is not None:
        dev.status = payload.status.upper()
    if payload.config is not None:
        try:
            current = json.loads(dev.config_json) if dev.config_json else {}
        except json.JSONDecodeError:
            current = {}
        current.update(payload.config)
        dev.config_json = json.dumps(current)
    db.commit()
    db.refresh(dev)
    return serialize_device(dev)


@router.delete("/{device_id}")
def delete_device(device_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    dev = db.get(Device, device_id)
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found.")
    name = dev.name
    db.delete(dev)
    db.commit()
    return {"deleted": True, "id": device_id, "name": name}
