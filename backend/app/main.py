"""SentinelLab FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    analytics,
    auth,
    dashboard,
    devices,
    events,
    network,
    reports,
    scenarios,
    security,
    settings as settings_router,
    simulation,
)
from app.core.auth import is_local_websocket, is_remote_auth_required, verify_session_token
from app.core.config import settings
from app.core.database import SessionLocal, init_database
from app.core.logging_config import setup_logging
from app.core.seed import seed_database
from app.core.ws_manager import ws_manager
from app.models.entities import AppSetting
from app.network.monitor import get_system_metrics
from app.simulation.engine import simulation_engine
import psutil

logger = setup_logging(settings.log_level)
_monitor_task: asyncio.Task[None] | None = None
_monitor_stop = asyncio.Event()


async def _system_monitor_loop() -> None:
    """Broadcast lightweight real OS CPU/RAM/network telemetry over WebSockets."""
    while not _monitor_stop.is_set():
        interval = settings.monitor_interval_seconds
        try:
            db = SessionLocal()
            try:
                enabled_row = db.get(AppSetting, "monitoring_enabled")
                enabled = json.loads(enabled_row.value_json) if enabled_row else True
                int_row = db.get(AppSetting, "monitor_interval_seconds")
                if int_row:
                    interval = max(1.0, min(30.0, float(json.loads(int_row.value_json))))
            finally:
                db.close()

            if enabled and ws_manager.client_count > 0:
                await ws_manager.broadcast("system_metrics", get_system_metrics())
        except Exception as exc:
            logger.debug("System monitor loop warning: %s", exc)
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    global _monitor_task
    logger.info("Starting %s v%s...", settings.app_name, settings.app_version)
    psutil.cpu_percent(interval=None)  # Prime non-blocking CPU counter so first API read is accurate.
    init_database()
    db = SessionLocal()
    try:
        seed_database(db)
        auto_row = db.get(AppSetting, "sim_auto_start")
        auto_start = json.loads(auto_row.value_json) if auto_row else True
        if auto_start:
            simulation_engine.start(db)
    finally:
        db.close()

    _monitor_stop.clear()
    _monitor_task = asyncio.create_task(_system_monitor_loop())
    yield

    logger.info("Shutting down %s...", settings.app_name)
    _monitor_stop.set()
    if _monitor_task and not _monitor_task.done():
        _monitor_task.cancel()
        try:
            await _monitor_task
        except asyncio.CancelledError:
            pass
    await simulation_engine.shutdown()


app = FastAPI(
    title="SentinelLab API",
    description=(
        "Intelligent Cybersecurity, Network Monitoring & Virtual Electronics Simulation Platform. "
        "Separates LIVE OS/network measurements from SIMULATED virtual IoT telemetry and TEST events."
    ),
    version=settings.app_version,
    lifespan=lifespan,
)

# Restrict CORS to configured localhost origins and private LAN HTTP origins for mobile access.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled API exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred.", "error_type": type(exc).__name__},
    )


@app.get("/api/health", tags=["Health"])
def health_check() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "simulation_status": simulation_engine.status,
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    db = SessionLocal()
    try:
        if not is_local_websocket(websocket) and is_remote_auth_required(db):
            token = websocket.query_params.get("token")
            if not verify_session_token(db, token):
                await websocket.close(code=1008, reason="Authentication required for remote LAN client")
                return
    finally:
        db.close()

    await ws_manager.connect(websocket)
    try:
        await websocket.send_json(
            {
                "type": "connected",
                "data": {
                    "app": settings.app_name,
                    "version": settings.app_version,
                    "simulation_status": simulation_engine.status,
                },
            }
        )
        while True:
            # Keep connection alive; ignore unexpected payloads safely.
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong", "data": {"ok": True}})
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("WebSocket error: %s", exc)
    finally:
        await ws_manager.disconnect(websocket)


app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(network.router)
app.include_router(devices.router)
app.include_router(security.router)
app.include_router(events.router)
app.include_router(simulation.router)
app.include_router(scenarios.router)
app.include_router(analytics.router)
app.include_router(reports.router)
app.include_router(settings_router.router)
