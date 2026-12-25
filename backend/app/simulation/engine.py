"""Virtual Electronics & IoT Lab simulation engine.

Runs real backend simulation logic in SQLite with physical-style drift,
noise, actuator interlocks (e.g., cooling fan relay responding to temperature),
manual overrides, threshold breach evaluation, and anomaly injection.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.ws_manager import ws_manager
from app.models.entities import AppSetting, Device, SensorReading, SimulationSession
from app.security.detection import detection_engine, serialize_event

logger = logging.getLogger("sentinellab.simulation")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


DEVICE_DEFAULTS: dict[str, dict[str, Any]] = {
    "temperature_sensor": {
        "unit": "°C",
        "baseline": 24.0,
        "current_value": 24.0,
        "drift_rate": 0.15,
        "noise": 0.35,
        "min_threshold": 15.0,
        "max_threshold": 36.0,
        "manual_override": None,
    },
    "humidity_sensor": {
        "unit": "%RH",
        "baseline": 48.0,
        "current_value": 48.0,
        "noise": 1.1,
        "min_threshold": 25.0,
        "max_threshold": 75.0,
        "manual_override": None,
    },
    "motion_detector": {
        "unit": "events",
        "current_value": 0.0,
        "trigger_probability": 0.1,
        "max_threshold": 0.5,
        "manual_override": None,
    },
    "light_sensor": {
        "unit": "lux",
        "baseline": 320.0,
        "current_value": 320.0,
        "noise": 18.0,
        "min_threshold": 40.0,
        "max_threshold": 900.0,
        "manual_override": None,
    },
    "virtual_relay": {
        "unit": "state",
        "state": "OFF",
        "current_value": 0.0,
        "auto_interlock": True,
        "trip_threshold": 36.0,
    },
    "smart_switch": {
        "unit": "W",
        "state": "ON",
        "nominal_watts": 40.0,
        "current_value": 40.0,
        "max_threshold": 120.0,
    },
    "virtual_gateway": {
        "unit": "pkt/s",
        "baseline": 18.0,
        "current_value": 18.0,
        "noise": 3.0,
        "max_threshold": 200.0,
        "queue_depth": 4,
        "connected_nodes": 0,
        "manual_override": None,
    },
}

METRIC_NAMES: dict[str, str] = {
    "temperature_sensor": "temperature",
    "humidity_sensor": "humidity",
    "motion_detector": "motion",
    "light_sensor": "illuminance",
    "virtual_relay": "relay_state",
    "smart_switch": "power_draw",
    "virtual_gateway": "packet_rate",
}


class SimulationEngine:
    """Backend state machine managing virtual IoT devices and sensor physics."""

    def __init__(self) -> None:
        self.status: str = "STOPPED"  # RUNNING | PAUSED | STOPPED
        self.tick_count: int = 0
        self.session_id: str | None = None
        self.last_tick_at: datetime | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._rng = random.Random()

    def get_tick_seconds(self, db: Session) -> float:
        row = db.get(AppSetting, "sim_tick_seconds")
        if row is None:
            return 2.0
        try:
            return max(0.5, min(30.0, float(json.loads(row.value_json))))
        except (ValueError, TypeError, json.JSONDecodeError):
            return 2.0

    def get_state_summary(self, db: Session) -> dict[str, Any]:
        devices = db.query(Device).filter_by(is_virtual=True).order_by(Device.created_at.asc()).all()
        return {
            "status": self.status,
            "source": "SIMULATED",
            "tick_count": self.tick_count,
            "tick_seconds": self.get_tick_seconds(db),
            "session_id": self.session_id,
            "last_tick_at": self.last_tick_at.isoformat() if self.last_tick_at else None,
            "device_count": len(devices),
            "active_device_count": sum(1 for d in devices if d.status == "ONLINE"),
        }

    def start(self, db: Session) -> dict[str, Any]:
        if self.status == "RUNNING":
            return self.get_state_summary(db)
        if self.status == "STOPPED" or self.session_id is None:
            sim_sess = SimulationSession(
                name="Virtual Electronics Lab Session",
                mode="LAB",
                status="RUNNING",
                started_at=_utcnow(),
            )
            db.add(sim_sess)
            db.commit()
            db.refresh(sim_sess)
            self.session_id = sim_sess.id
        else:
            existing = db.get(SimulationSession, self.session_id)
            if existing:
                existing.status = "RUNNING"
                db.commit()

        self.status = "RUNNING"
        self._stop_event.clear()
        if self._task is None or self._task.done():
            try:
                loop = asyncio.get_running_loop()
                self._task = loop.create_task(self._run_loop())
            except RuntimeError:
                # Called from sync test context without running loop; step() remains available.
                pass
        logger.info("Simulation engine started (session=%s)", self.session_id)
        return self.get_state_summary(db)

    def pause(self, db: Session) -> dict[str, Any]:
        if self.status == "RUNNING":
            self.status = "PAUSED"
            if self.session_id:
                sim_sess = db.get(SimulationSession, self.session_id)
                if sim_sess:
                    sim_sess.status = "PAUSED"
                    db.commit()
            logger.info("Simulation engine paused")
        return self.get_state_summary(db)

    def stop(self, db: Session) -> dict[str, Any]:
        self.status = "STOPPED"
        self._stop_event.set()
        if self.session_id:
            sim_sess = db.get(SimulationSession, self.session_id)
            if sim_sess:
                sim_sess.status = "STOPPED"
                sim_sess.stopped_at = _utcnow()
                sim_sess.summary_json = json.dumps(
                    {
                        "total_ticks": self.tick_count,
                        "events_generated": sim_sess.events_generated,
                        "alerts_triggered": sim_sess.alerts_triggered,
                    }
                )
                db.commit()
        self.session_id = None
        logger.info("Simulation engine stopped")
        return self.get_state_summary(db)

    async def shutdown(self) -> None:
        self.status = "STOPPED"
        self._stop_event.set()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            tick_interval = 2.0
            if self.status == "RUNNING":
                db = SessionLocal()
                try:
                    tick_interval = self.get_tick_seconds(db)
                    snapshot = self.step(db)
                except Exception as exc:
                    logger.exception("Simulation tick error: %s", exc)
                    snapshot = None
                finally:
                    db.close()

                if snapshot is not None:
                    await ws_manager.broadcast("simulation_tick", snapshot)
                    for alert_dict in snapshot.get("alerts", []):
                        await ws_manager.broadcast("security_event", alert_dict)
            await asyncio.sleep(tick_interval)

    def step(self, db: Session) -> dict[str, Any]:
        """Execute a single deterministic physics tick for all virtual devices."""
        self.tick_count += 1
        now = _utcnow()
        self.last_tick_at = now
        devices = db.query(Device).filter_by(is_virtual=True).order_by(Device.created_at.asc()).all()
        device_map = {d.id: d for d in devices}
        non_gateway_count = sum(1 for d in devices if d.device_type != "virtual_gateway")

        readings_payload: list[dict[str, Any]] = []
        alerts_payload: list[dict[str, Any]] = []
        temp_values: dict[str, float] = {}

        # Pass 1: Sensors, Smart Switches, Gateways
        for dev in devices:
            if dev.device_type == "virtual_relay":
                continue
            cfg = self._load_config(dev)
            prev_val = float(cfg.get("current_value", cfg.get("baseline", 0.0)))
            manual = cfg.get("manual_override")
            metric = METRIC_NAMES.get(dev.device_type, "value")
            unit = str(cfg.get("unit", ""))
            min_th = float(cfg["min_threshold"]) if cfg.get("min_threshold") is not None else None
            max_th = float(cfg["max_threshold"]) if cfg.get("max_threshold") is not None else None
            is_manual_anomaly = bool(cfg.pop("pending_anomaly_flag", False))

            if manual is not None:
                new_val = float(manual)
            elif dev.device_type == "temperature_sensor":
                baseline = float(cfg.get("baseline", 24.0))
                drift = float(cfg.get("drift_rate", 0.15))
                noise = float(cfg.get("noise", 0.35))
                wave = math.sin(self.tick_count / 10.0) * 1.6
                # Gentle mean reversion with thermal drift
                cooling = -0.35 if self._is_linked_relay_on(device_map, cfg) else 0.0
                new_val = prev_val + (baseline + wave - prev_val) * 0.18 + drift + cooling + self._rng.uniform(-noise, noise)
                new_val = max(-10.0, min(95.0, new_val))
            elif dev.device_type == "humidity_sensor":
                baseline = float(cfg.get("baseline", 48.0))
                noise = float(cfg.get("noise", 1.1))
                wave = math.cos(self.tick_count / 14.0) * 4.5
                new_val = prev_val + (baseline + wave - prev_val) * 0.2 + self._rng.uniform(-noise, noise)
                new_val = max(5.0, min(99.0, new_val))
            elif dev.device_type == "motion_detector":
                prob = float(cfg.get("trigger_probability", 0.12))
                new_val = 1.0 if self._rng.random() < prob else 0.0
            elif dev.device_type == "light_sensor":
                baseline = float(cfg.get("baseline", 340.0))
                noise = float(cfg.get("noise", 18.0))
                wave = math.sin(self.tick_count / 20.0) * 120.0
                new_val = max(0.0, baseline + wave + self._rng.uniform(-noise, noise))
            elif dev.device_type == "smart_switch":
                state = str(cfg.get("state", "ON")).upper()
                nominal = float(cfg.get("nominal_watts", 42.0))
                new_val = max(0.0, nominal + self._rng.uniform(-2.5, 2.5)) if state == "ON" else 0.0
            elif dev.device_type == "virtual_gateway":
                baseline = float(cfg.get("baseline", 18.0))
                noise = float(cfg.get("noise", 3.0))
                cfg["connected_nodes"] = non_gateway_count
                new_val = max(0.0, baseline + non_gateway_count * 1.4 + self._rng.uniform(-noise, noise))
                cfg["queue_depth"] = max(1, int(round(new_val / 5.5)))
            else:
                new_val = prev_val

            new_val = round(new_val, 2)
            cfg["current_value"] = new_val
            if dev.device_type == "temperature_sensor":
                temp_values[dev.id] = new_val

            is_anomaly = False
            reading_status = "NORMAL"
            if (max_th is not None and new_val > max_th) or (min_th is not None and new_val < min_th) or is_manual_anomaly:
                is_anomaly = True
                reading_status = "CRITICAL" if is_manual_anomaly or (max_th and new_val > max_th * 1.2) else "WARNING"
            elif dev.device_type == "motion_detector" and new_val >= 1.0:
                reading_status = "ACTIVE"

            dev.config_json = json.dumps(cfg)
            dev.last_seen = now
            dev.status = "ALERT" if is_anomaly else "ONLINE"

            reading = SensorReading(
                device_id=dev.id,
                metric=metric,
                value=new_val,
                unit=unit,
                status=reading_status,
                is_anomaly=is_anomaly,
                source="SIMULATED",
                recorded_at=now,
            )
            db.add(reading)
            readings_payload.append(
                {
                    "device_id": dev.id,
                    "device_name": dev.name,
                    "device_type": dev.device_type,
                    "metric": metric,
                    "value": new_val,
                    "unit": unit,
                    "status": reading_status,
                    "is_anomaly": is_anomaly,
                    "source": "SIMULATED",
                    "recorded_at": now.isoformat(),
                }
            )

            if is_anomaly and dev.device_type != "motion_detector":
                alert = detection_engine.evaluate_sensor_reading(
                    db,
                    device_id=dev.id,
                    device_name=dev.name,
                    metric=metric,
                    value=new_val,
                    unit=unit,
                    min_threshold=min_th,
                    max_threshold=max_th,
                    source="SIMULATED",
                    is_manual_anomaly=is_manual_anomaly,
                )
                if alert:
                    alerts_payload.append(serialize_event(alert))

        # Pass 2: Virtual Relays (interlock logic reacts to linked temperature sensor)
        for dev in devices:
            if dev.device_type != "virtual_relay":
                continue
            cfg = self._load_config(dev)
            state = str(cfg.get("state", "OFF")).upper()
            auto_interlock = bool(cfg.get("auto_interlock", True))
            source_id = cfg.get("source_sensor_id")
            trip_th = float(cfg.get("trip_threshold", 36.0))
            if auto_interlock and source_id and source_id in temp_values:
                temp_val = temp_values[source_id]
                if temp_val >= trip_th and state != "ON":
                    state = "ON"
                    cfg["last_interlock_reason"] = f"Auto-energized: linked sensor reached {temp_val:.1f} °C"
                elif temp_val <= trip_th - 4.0 and state == "ON" and cfg.get("last_interlock_reason"):
                    state = "OFF"
                    cfg["last_interlock_reason"] = f"Auto-released: linked sensor cooled to {temp_val:.1f} °C"

            cfg["state"] = state
            cfg["current_value"] = 1.0 if state == "ON" else 0.0
            dev.config_json = json.dumps(cfg)
            dev.last_seen = now
            dev.status = "ONLINE"

            reading = SensorReading(
                device_id=dev.id,
                metric="relay_state",
                value=cfg["current_value"],
                unit="state",
                status="ACTIVE" if state == "ON" else "NORMAL",
                is_anomaly=False,
                source="SIMULATED",
                recorded_at=now,
            )
            db.add(reading)
            readings_payload.append(
                {
                    "device_id": dev.id,
                    "device_name": dev.name,
                    "device_type": dev.device_type,
                    "metric": "relay_state",
                    "value": cfg["current_value"],
                    "unit": "state",
                    "state": state,
                    "status": "ACTIVE" if state == "ON" else "NORMAL",
                    "is_anomaly": False,
                    "source": "SIMULATED",
                    "recorded_at": now.isoformat(),
                }
            )

        if self.session_id:
            sim_sess = db.get(SimulationSession, self.session_id)
            if sim_sess:
                sim_sess.events_generated += len(readings_payload)
                sim_sess.alerts_triggered += len(alerts_payload)

        # Keep SQLite lean on low-storage laptops by pruning oldest readings beyond retention.
        if self.tick_count % 30 == 0:
            self._prune_old_readings(db)

        db.commit()
        return {
            "status": self.status,
            "source": "SIMULATED",
            "tick_count": self.tick_count,
            "timestamp": now.isoformat(),
            "readings": readings_payload,
            "alerts": alerts_payload,
        }

    def _is_linked_relay_on(self, device_map: dict[str, Device], sensor_cfg: dict[str, Any]) -> bool:
        relay_id = sensor_cfg.get("linked_relay_id")
        if not relay_id or relay_id not in device_map:
            return False
        relay_cfg = self._load_config(device_map[relay_id])
        return str(relay_cfg.get("state", "OFF")).upper() == "ON"

    def _load_config(self, dev: Device) -> dict[str, Any]:
        try:
            loaded = json.loads(dev.config_json) if dev.config_json else {}
            return loaded if isinstance(loaded, dict) else {}
        except json.JSONDecodeError:
            return {}

    def _prune_old_readings(self, db: Session) -> None:
        retention_row = db.get(AppSetting, "retention_days")
        days = 30
        if retention_row:
            try:
                days = max(1, int(json.loads(retention_row.value_json)))
            except (ValueError, TypeError, json.JSONDecodeError):
                days = 30
        cutoff = _utcnow() - timedelta(days=days)
        db.query(SensorReading).filter(SensorReading.recorded_at < cutoff).delete()

    def apply_override(
        self,
        db: Session,
        device: Device,
        *,
        value: float | None = None,
        state: str | None = None,
        anomaly: bool = False,
        clear_override: bool = False,
    ) -> dict[str, Any]:
        cfg = self._load_config(device)
        if clear_override:
            cfg["manual_override"] = None
            cfg.pop("pending_anomaly_flag", None)
            device.status = "ONLINE"
        else:
            if state is not None and device.device_type in ("virtual_relay", "smart_switch"):
                cfg["state"] = state.upper()
                if device.device_type == "virtual_relay":
                    cfg["current_value"] = 1.0 if state.upper() == "ON" else 0.0
                    cfg.pop("last_interlock_reason", None)
                else:
                    cfg["current_value"] = float(cfg.get("nominal_watts", 42.0)) if state.upper() == "ON" else 0.0
            if value is not None:
                cfg["manual_override"] = float(value)
                cfg["current_value"] = float(value)
            if anomaly:
                cfg["pending_anomaly_flag"] = True
                if value is None:
                    # Controlled anomaly values appropriate per sensor type.
                    max_th = float(cfg.get("max_threshold", 40.0))
                    if device.device_type == "temperature_sensor":
                        spike = round(max_th + 12.5, 2)
                    elif device.device_type == "humidity_sensor":
                        spike = round(min(97.0, max_th + 15.0), 2)
                    elif device.device_type == "light_sensor":
                        spike = round(max_th + 260.0, 2)
                    elif device.device_type == "virtual_gateway":
                        spike = round(max_th + 340.0, 2)
                    elif device.device_type == "motion_detector":
                        spike = 1.0
                    else:
                        spike = round(max_th + 10.0, 2)
                    cfg["manual_override"] = spike
                    cfg["current_value"] = spike

        device.config_json = json.dumps(cfg)
        device.last_seen = _utcnow()
        db.commit()

        # Immediately emit one reading & evaluate detection when overriding or injecting anomaly
        val = float(cfg.get("current_value", 0.0))
        metric = METRIC_NAMES.get(device.device_type, "value")
        unit = str(cfg.get("unit", ""))
        min_th = float(cfg["min_threshold"]) if cfg.get("min_threshold") is not None else None
        max_th = float(cfg["max_threshold"]) if cfg.get("max_threshold") is not None else None
        is_anom = anomaly or (
            device.device_type not in ("virtual_relay", "motion_detector")
            and ((max_th is not None and val > max_th) or (min_th is not None and val < min_th))
        )
        reading = SensorReading(
            device_id=device.id,
            metric=metric,
            value=val,
            unit=unit,
            status="CRITICAL" if anomaly else ("WARNING" if is_anom else "NORMAL"),
            is_anomaly=is_anom,
            source="SIMULATED",
            recorded_at=_utcnow(),
        )
        db.add(reading)
        device.status = "ALERT" if is_anom else "ONLINE"
        db.commit()

        alert_dict = None
        if is_anom:
            alert = detection_engine.evaluate_sensor_reading(
                db,
                device_id=device.id,
                device_name=device.name,
                metric=metric,
                value=val,
                unit=unit,
                min_threshold=min_th,
                max_threshold=max_th,
                source="SIMULATED",
                is_manual_anomaly=anomaly,
            )
            if alert:
                alert_dict = serialize_event(alert)
            cfg.pop("pending_anomaly_flag", None)
            device.config_json = json.dumps(cfg)
            db.commit()

        return {
            "device_id": device.id,
            "config": cfg,
            "status": device.status,
            "reading": {
                "metric": metric,
                "value": val,
                "unit": unit,
                "is_anomaly": is_anom,
                "source": "SIMULATED",
            },
            "alert": alert_dict,
        }


simulation_engine = SimulationEngine()
