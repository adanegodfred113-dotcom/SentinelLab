"""Safe isolated Security Scenario Lab API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.auth import require_access
from app.core.database import get_db
from app.core.ws_manager import ws_manager
from app.models.entities import SimulationScenario, SimulationSession
from app.security.scenarios import reset_scenario, run_scenario, serialize_scenario

router = APIRouter(prefix="/api/scenarios", tags=["Scenarios"])


@router.get("")
def list_scenarios(request: Request, db: Session = Depends(get_db)) -> list[dict]:
    require_access(request, db)
    scenarios = db.query(SimulationScenario).order_by(SimulationScenario.name.asc()).all()
    result = []
    for sc in scenarios:
        latest = (
            db.query(SimulationSession)
            .filter_by(scenario_id=sc.id)
            .order_by(SimulationSession.started_at.desc())
            .first()
        )
        result.append(serialize_scenario(sc, latest))
    return result


@router.post("/{code}/run")
async def execute_scenario(code: str, request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    try:
        outcome = run_scenario(db, code)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    for alert in outcome.get("alerts", []):
        await ws_manager.broadcast("security_event", alert)
    return outcome


@router.post("/{code}/reset")
def reset_scenario_route(code: str, request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    try:
        return reset_scenario(db, code)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
