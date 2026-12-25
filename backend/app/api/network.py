"""Network monitoring, connectivity diagnostics, and safe local discovery routes."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.auth import require_access
from app.core.database import SessionLocal, get_db
from app.core.ws_manager import ws_manager
from app.models.entities import DiagnosticResult
from app.network.monitor import (
    collect_interfaces,
    get_active_connections,
    get_default_gateway_and_dns,
    get_primary_local_ip,
    get_system_metrics,
    run_dns_test,
    run_gateway_test,
    run_ping_test,
    subnet_scanner,
    validate_authorized_private_subnet,
)
from app.schemas.schemas import DnsTestRequest, PingRequest, SubnetScanRequest
from app.security.detection import detection_engine, serialize_event

router = APIRouter(prefix="/api/network", tags=["Network"])


@router.get("/info")
def network_info(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    interfaces = collect_interfaces(db)
    gateway, dns_servers = get_default_gateway_and_dns()
    local_ip = get_primary_local_ip()
    suggested_subnet = next((i["suggested_subnet"] for i in interfaces if i.get("suggested_subnet")), None)
    return {
        "connected": local_ip is not None,
        "local_ip": local_ip,
        "gateway": gateway,
        "dns_servers": dns_servers,
        "suggested_subnet": suggested_subnet,
        "interfaces": interfaces,
        "system": get_system_metrics(),
        "source": "LIVE",
    }


@router.get("/connections")
def network_connections(
    request: Request,
    evaluate: bool = False,
    limit: int = 80,
    db: Session = Depends(get_db),
) -> dict:
    require_access(request, db)
    data = get_active_connections(limit=max(10, min(200, limit)))
    generated_alerts = []
    if evaluate and data["connections"]:
        alerts = detection_engine.evaluate_connection_sample(db, connections=data["connections"], source="LIVE")
        generated_alerts = [serialize_event(a) for a in alerts]
    data["alerts_triggered"] = generated_alerts
    return data


@router.post("/diagnostics/ping")
def ping_test(payload: PingRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    try:
        return run_ping_test(db, payload.target, count=payload.count)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/diagnostics/dns")
def dns_test(payload: DnsTestRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    try:
        return run_dns_test(db, payload.hostname)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/diagnostics/gateway")
def gateway_test(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    return run_gateway_test(db)


@router.get("/diagnostics/history")
def diagnostics_history(request: Request, limit: int = 25, db: Session = Depends(get_db)) -> list[dict]:
    require_access(request, db)
    rows = (
        db.query(DiagnosticResult)
        .order_by(DiagnosticResult.executed_at.desc())
        .limit(max(1, min(100, limit)))
        .all()
    )
    out = []
    for r in rows:
        try:
            details = json.loads(r.details_json) if r.details_json else {}
        except json.JSONDecodeError:
            details = {}
        out.append(
            {
                "id": r.id,
                "check_type": r.check_type,
                "target": r.target,
                "success": r.success,
                "latency_ms": r.latency_ms,
                "packet_loss_pct": r.packet_loss_pct,
                "details": details,
                "source": r.source,
                "executed_at": r.executed_at.isoformat(),
            }
        )
    return out


def _background_scan(subnet_str: str, max_hosts: int) -> None:
    db = SessionLocal()
    try:
        result = subnet_scanner.scan_sync(db, subnet_str, max_hosts=max_hosts)
        try:
            loop = asyncio.new_event_loop()
            loop.run_until_complete(ws_manager.broadcast("scan_update", result))
            loop.close()
        except Exception:
            pass
    finally:
        db.close()


@router.post("/discovery/scan")
def start_discovery_scan(
    payload: SubnetScanRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    require_access(request, db)
    if not payload.authorized:
        raise HTTPException(
            status_code=400,
            detail="Explicit authorization confirmation is required before running local subnet discovery.",
        )
    if subnet_scanner.status == "RUNNING":
        raise HTTPException(status_code=409, detail="A subnet discovery scan is already running.")
    try:
        net = validate_authorized_private_subnet(payload.subnet)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    background_tasks.add_task(_background_scan, str(net), payload.max_hosts)
    return {
        "status": "STARTED",
        "subnet": str(net),
        "max_hosts": payload.max_hosts,
        "message": f"Started conservative discovery scan on authorized subnet {net}.",
        "source": "LIVE",
    }


@router.get("/discovery/status")
def discovery_status(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    return {
        **subnet_scanner.get_status(),
        "devices": subnet_scanner.last_results,
    }


@router.post("/discovery/cancel")
def cancel_discovery(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    return subnet_scanner.cancel()
