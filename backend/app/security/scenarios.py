"""Safe, isolated Security Scenario Lab runner.

All scenarios run exclusively against virtual SentinelLab devices using
synthetic events. Zero external network traffic or real attacks are performed.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import Device, SecurityEvent, SimulationScenario, SimulationSession
from app.security.detection import detection_engine, serialize_event
from app.simulation.engine import simulation_engine

logger = logging.getLogger("sentinellab.scenarios")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def serialize_scenario(sc: SimulationScenario, latest_session: SimulationSession | None = None) -> dict[str, Any]:
    return {
        "id": sc.id,
        "code": sc.code,
        "name": sc.name,
        "category": sc.category,
        "severity": sc.severity,
        "description": sc.description,
        "steps": json.loads(sc.steps_json) if sc.steps_json else [],
        "defensive_recommendations": (
            json.loads(sc.defensive_recommendations_json) if sc.defensive_recommendations_json else []
        ),
        "latest_session": _serialize_session(latest_session) if latest_session else None,
        "source": "SIMULATED",
    }


def _serialize_session(sess: SimulationSession | None) -> dict[str, Any] | None:
    if sess is None:
        return None
    try:
        summary = json.loads(sess.summary_json) if sess.summary_json else {}
    except json.JSONDecodeError:
        summary = {}
    return {
        "id": sess.id,
        "scenario_id": sess.scenario_id,
        "name": sess.name,
        "mode": sess.mode,
        "status": sess.status,
        "started_at": sess.started_at.isoformat() if sess.started_at else None,
        "stopped_at": sess.stopped_at.isoformat() if sess.stopped_at else None,
        "events_generated": sess.events_generated,
        "alerts_triggered": sess.alerts_triggered,
        "summary": summary,
    }


def run_scenario(db: Session, code: str) -> dict[str, Any]:
    sc = db.query(SimulationScenario).filter_by(code=code).first()
    if sc is None:
        raise ValueError(f"Unknown scenario code: {code}")

    gw = db.query(Device).filter_by(device_type="virtual_gateway", is_virtual=True).first()
    temp = db.query(Device).filter_by(device_type="temperature_sensor", is_virtual=True).first()
    relay = db.query(Device).filter_by(device_type="virtual_relay", is_virtual=True).first()
    switch = db.query(Device).filter_by(device_type="smart_switch", is_virtual=True).first()

    sess = SimulationSession(
        scenario_id=sc.id,
        name=sc.name,
        mode="SCENARIO",
        status="RUNNING",
        started_at=_utcnow(),
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)

    generated_events = 0
    alerts: list[SecurityEvent] = []
    notes: list[str] = []

    if code == "port_scan":
        ports = [21, 22, 23, 80, 443, 445, 502, 1883, 3306, 3389, 5432, 8080, 8443, 9100]
        target_ip = gw.ip_address if gw and gw.ip_address else "10.200.0.1"
        for port in ports:
            generated_events += 1
            ev = detection_engine.evaluate_port_probe(
                db,
                source_ip="10.200.0.50",
                target_ip=target_ip,
                port=port,
                source="SIMULATED",
                device_id=gw.id if gw else None,
                bypass_cooldown=(port == ports[-1]),
            )
            if ev:
                alerts.append(ev)
        notes.append(f"Emitted {len(ports)} synthetic probe events against isolated target {target_ip}.")

    elif code == "failed_logins":
        target_name = gw.name if gw else "Virtual IoT Gateway"
        for idx in range(8):
            generated_events += 1
            ev = detection_engine.evaluate_failed_login(
                db,
                source_ip="10.200.0.77",
                target_service=target_name,
                username="admin" if idx < 5 else "operator",
                source="SIMULATED",
                device_id=gw.id if gw else None,
                bypass_cooldown=(idx == 7),
            )
            if ev:
                alerts.append(ev)
        notes.append("Generated 8 synthetic failed authentication attempts inside the detection window.")

    elif code == "connection_burst":
        generated_events = 36
        target_dev = switch or gw
        ev = detection_engine.create_event(
            db,
            rule_code="CONNECTION_BURST",
            source="SIMULATED",
            device_id=target_dev.id if target_dev else None,
            title=f"Synthetic connection burst from {target_dev.name if target_dev else 'virtual node'}",
            description="Simulated burst of 36 outbound connection attempts in 8 seconds inside the virtual lab.",
            evidence={
                "connections_in_window": 36,
                "window_seconds": 8,
                "baseline_rate": 4,
                "node_ip": target_dev.ip_address if target_dev else "10.200.0.16",
            },
            uncertainty_note=(
                "Synthetic scenario replay. In real environments, verify firmware retry loops "
                "or telemetry batching before concluding malicious intent."
            ),
            bypass_cooldown=True,
        )
        if ev:
            alerts.append(ev)
        notes.append("Simulated sudden 9x spike in outbound connection frequency.")

    elif code == "dos_pattern":
        generated_events = 780
        ev = detection_engine.create_event(
            db,
            rule_code="DOS_TRAFFIC_PATTERN",
            source="SIMULATED",
            device_id=gw.id if gw else None,
            title="Synthetic DoS traffic pattern at Virtual IoT Gateway",
            description="Simulated 780 req/s synthetic traffic surge exceeding the 500 req/s gateway protection threshold.",
            evidence={
                "peak_rate_rps": 780,
                "baseline_rate_rps": 18,
                "simulated_queue_depth": 142,
                "real_packets_transmitted": 0,
            },
            uncertainty_note=(
                "Zero real network flood packets were transmitted. This synthetic metric tests "
                "alert escalation and queue-saturation response logic."
            ),
            bypass_cooldown=True,
        )
        if ev:
            alerts.append(ev)
        notes.append("Injected synthetic high-volume traffic metric (0 real packets transmitted).")

    elif code == "compromised_iot":
        generated_events = 12
        if relay:
            simulation_engine.apply_override(db, relay, state="ON")
        ev = detection_engine.create_event(
            db,
            rule_code="COMPROMISED_IOT_BEHAVIOR",
            source="SIMULATED",
            device_id=gw.id if gw else None,
            title="Simulated compromised IoT node behaviour",
            description=(
                "Correlated unauthorized Virtual Relay toggle with anomalous outbound beacon metadata "
                "on the isolated lab segment."
            ),
            evidence={
                "relay_state_change": "OFF -> ON (unauthenticated)",
                "anomalous_beacon_dest": "10.200.0.250:4444 (sandbox placeholder)",
                "malformed_frames": 9,
                "gateway_id": gw.id if gw else None,
            },
            uncertainty_note=(
                "Combined heuristic anomaly across simulated actuator and gateway signals. "
                "Investigate firmware integrity and command audit logs."
            ),
            bypass_cooldown=True,
        )
        if ev:
            alerts.append(ev)
        notes.append("Triggered multi-signal IoT compromise correlation on virtual relay and gateway.")

    elif code == "abnormal_sensor":
        generated_events = 3
        if temp:
            res = simulation_engine.apply_override(db, temp, value=48.5, anomaly=True)
            if res.get("alert"):
                ev = db.get(SecurityEvent, res["alert"]["id"])
                if ev:
                    alerts.append(ev)
            simulation_engine.step(db)
            notes.append("Injected controlled thermal spike (48.5 °C) and evaluated relay safety interlock.")
        else:
            ev = detection_engine.evaluate_sensor_reading(
                db,
                device_id="sim-temp-virtual",
                device_name="Virtual Temperature Sensor",
                metric="temperature",
                value=48.5,
                unit="°C",
                min_threshold=15.0,
                max_threshold=36.0,
                source="SIMULATED",
                is_manual_anomaly=True,
            )
            if ev:
                alerts.append(ev)
            notes.append("Evaluated synthetic abnormal temperature reading.")

    sess.events_generated = generated_events
    sess.alerts_triggered = len(alerts)
    sess.status = "COMPLETED"
    sess.stopped_at = _utcnow()
    summary = {
        "scenario_code": sc.code,
        "notes": notes,
        "alert_codes": [a.event_code for a in alerts],
        "defensive_recommendations": json.loads(sc.defensive_recommendations_json or "[]"),
        "source": "SIMULATED",
    }
    sess.summary_json = json.dumps(summary)
    db.commit()
    db.refresh(sess)

    return {
        "scenario": serialize_scenario(sc, sess),
        "session": _serialize_session(sess),
        "alerts": [serialize_event(a) for a in alerts],
    }


def reset_scenario(db: Session, code: str) -> dict[str, Any]:
    sc = db.query(SimulationScenario).filter_by(code=code).first()
    if sc is None:
        raise ValueError(f"Unknown scenario code: {code}")

    if code == "abnormal_sensor":
        temp = db.query(Device).filter_by(device_type="temperature_sensor", is_virtual=True).first()
        if temp:
            simulation_engine.apply_override(db, temp, clear_override=True)
    elif code == "compromised_iot":
        relay = db.query(Device).filter_by(device_type="virtual_relay", is_virtual=True).first()
        if relay:
            simulation_engine.apply_override(db, relay, state="OFF")

    detection_engine.reset_state()
    sess = SimulationSession(
        scenario_id=sc.id,
        name=f"{sc.name} (Reset)",
        mode="SCENARIO",
        status="IDLE",
        summary_json=json.dumps({"reset": True, "source": "SIMULATED"}),
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return serialize_scenario(sc, sess)
