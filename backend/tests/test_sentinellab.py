"""Comprehensive automated tests for SentinelLab backend."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Point tests at an isolated temporary SQLite database before importing app modules.
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["SENTINELLAB_DB_PATH"] = str(Path(_TMP_DIR.name) / "test_sentinellab.db")
os.environ["SENTINELLAB_LAN_PASSCODE"] = "654321"

from app.core.database import SessionLocal, engine, init_database  # noqa: E402
from app.core.seed import seed_database  # noqa: E402
from app.main import app  # noqa: E402
from app.network.monitor import validate_authorized_private_subnet  # noqa: E402
from app.security.detection import detection_engine  # noqa: E402


@pytest.fixture(scope="module")
def client() -> TestClient:
    init_database()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    detection_engine.reset_state()
    with TestClient(app) as tc:
        yield tc
    engine.dispose()


def test_health_and_about(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["app"] == "SentinelLab"

    about = client.get("/api/settings/about")
    assert about.status_code == 200
    assert about.json()["version"] == "1.0.0"


def test_dashboard_summary_uses_real_data(client: TestClient) -> None:
    r = client.get("/api/dashboard/summary")
    assert r.status_code == 200
    data = r.json()
    assert data["network"]["source"] == "LIVE"
    assert data["counts"]["simulated_devices"] >= 7
    assert "cpu_percent" in data["system"]
    assert "memory_percent" in data["system"]
    assert len(data["event_trends"]) == 12


def test_virtual_device_crud_and_persistence(client: TestClient) -> None:
    create = client.post(
        "/api/devices",
        json={"name": "Test Bench Temp", "device_type": "temperature_sensor", "config": {"max_threshold": 30.0}},
    )
    assert create.status_code == 201
    dev = create.json()
    assert dev["source"] == "SIMULATED"
    assert dev["is_virtual"] is True
    dev_id = dev["id"]

    fetched = client.get(f"/api/devices/{dev_id}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Test Bench Temp"

    patched = client.patch(f"/api/devices/{dev_id}", json={"name": "Updated Bench Temp"})
    assert patched.status_code == 200
    assert patched.json()["name"] == "Updated Bench Temp"

    deleted = client.delete(f"/api/devices/{dev_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/devices/{dev_id}").status_code == 404


def test_simulation_lifecycle_and_anomaly_detection(client: TestClient) -> None:
    start = client.post("/api/simulation/start")
    assert start.status_code == 200
    assert start.json()["status"] == "RUNNING"

    pause = client.post("/api/simulation/pause")
    assert pause.status_code == 200
    assert pause.json()["status"] == "PAUSED"

    step = client.post("/api/simulation/step")
    assert step.status_code == 200
    assert len(step.json()["readings"]) >= 7
    assert all(r["source"] == "SIMULATED" for r in step.json()["readings"])

    # Trigger controlled anomaly on starter temperature sensor
    override = client.post(
        "/api/simulation/devices/vdev-temp-01/override",
        json={"value": 52.0, "anomaly": True},
    )
    assert override.status_code == 200
    assert override.json()["alert"] is not None
    assert override.json()["alert"]["source"] == "SIMULATED"
    assert override.json()["alert"]["severity"] in ("HIGH", "CRITICAL", "MEDIUM")

    # Verify relay interlock reacts when stepping simulation
    step2 = client.post("/api/simulation/step")
    assert step2.status_code == 200
    relay_reading = next(r for r in step2.json()["readings"] if r["device_id"] == "vdev-relay-01")
    assert relay_reading["state"] == "ON"

    # Clear override and stop simulation
    clear = client.post("/api/simulation/devices/vdev-temp-01/override", json={"clear_override": True})
    assert clear.status_code == 200
    stop = client.post("/api/simulation/stop")
    assert stop.status_code == 200
    assert stop.json()["status"] == "STOPPED"


def test_security_scenarios_and_alert_lifecycle(client: TestClient) -> None:
    scenarios = client.get("/api/scenarios").json()
    assert len(scenarios) == 6

    for code in ("port_scan", "failed_logins", "connection_burst", "dos_pattern", "compromised_iot"):
        res = client.post(f"/api/scenarios/{code}/run")
        assert res.status_code == 200, f"Scenario {code} failed: {res.text}"
        body = res.json()
        assert body["session"]["status"] == "COMPLETED"
        assert len(body["alerts"]) >= 1
        assert body["alerts"][0]["source"] == "SIMULATED"

    # Verify alert filtering, acknowledge, and resolve lifecycle
    events = client.get("/api/events?source=SIMULATED&severity=HIGH").json()
    assert events["total"] >= 1
    ev_id = events["items"][0]["id"]

    ack = client.patch(f"/api/events/{ev_id}/status", json={"status": "ACKNOWLEDGED"})
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKNOWLEDGED"

    res_ev = client.patch(f"/api/events/{ev_id}/status", json={"status": "RESOLVED"})
    assert res_ev.status_code == 200
    assert res_ev.json()["status"] == "RESOLVED"

    # Reset scenario
    rst = client.post("/api/scenarios/compromised_iot/reset")
    assert rst.status_code == 200
    assert rst.json()["latest_session"]["status"] == "IDLE"


def test_subnet_safety_guards(client: TestClient) -> None:
    # Direct validator checks: public IP and broad subnets MUST be rejected
    with pytest.raises(ValueError):
        validate_authorized_private_subnet("8.8.8.0/24")
    with pytest.raises(ValueError):
        validate_authorized_private_subnet("192.168.0.0/16")

    # API must require explicit authorization checkbox
    no_auth = client.post("/api/network/discovery/scan", json={"subnet": "192.168.1.0/24", "authorized": False})
    assert no_auth.status_code == 400

    # API must reject public range even if authorized=True
    pub = client.post("/api/network/discovery/scan", json={"subnet": "1.1.1.0/24", "authorized": True})
    assert pub.status_code == 400


def test_network_info_and_connections(client: TestClient) -> None:
    info = client.get("/api/network/info")
    assert info.status_code == 200
    assert info.json()["source"] == "LIVE"
    assert isinstance(info.json()["interfaces"], list)

    conns = client.get("/api/network/connections?limit=20")
    assert conns.status_code == 200
    assert conns.json()["source"] == "LIVE"


def test_report_generation_pdf_csv_json(client: TestClient) -> None:
    for fmt in ("PDF", "CSV", "JSON"):
        r = client.post("/api/reports", json={"title": f"Unit Test {fmt}", "format": fmt, "period_hours": 24})
        assert r.status_code == 201
        rec = r.json()
        assert rec["format"] == fmt
        assert rec["size_bytes"] > 0

        dl = client.get(f"/api/reports/{rec['id']}/download")
        assert dl.status_code == 200
        assert len(dl.content) > 0
        if fmt == "PDF":
            assert dl.content.startswith(b"%PDF")

        rm = client.delete(f"/api/reports/{rec['id']}")
        assert rm.status_code == 200


def test_settings_persistence_and_backup(client: TestClient) -> None:
    upd = client.put("/api/settings/retention_days", json={"value": 14})
    assert upd.status_code == 200
    all_settings = client.get("/api/settings").json()
    assert all_settings["values"]["retention_days"] == 14

    backup = client.post("/api/settings/backup")
    assert backup.status_code == 200
    assert backup.json()["created"] is True
    assert backup.json()["size_bytes"] > 0


def test_lan_auth_enforced_for_remote_clients(client: TestClient) -> None:
    # Simulate non-loopback phone request using X-Forwarded-For
    unauth = client.get("/api/dashboard/summary", headers={"X-Forwarded-For": "10.57.142.10"})
    assert unauth.status_code == 401

    # Pairing info must be blocked for remote clients
    blocked_pair = client.get("/api/auth/pairing-info", headers={"X-Forwarded-For": "10.57.142.10"})
    assert blocked_pair.status_code == 403

    # Wrong passcode rejected
    bad = client.post("/api/auth/login", json={"passcode": "000000"})
    assert bad.status_code == 401

    # Correct passcode issues working bearer token
    good = client.post("/api/auth/login", json={"passcode": "654321", "client_label": "test-phone"})
    assert good.status_code == 200
    token = good.json()["access_token"]

    authed = client.get(
        "/api/dashboard/summary",
        headers={"X-Forwarded-For": "10.57.142.10", "Authorization": f"Bearer {token}"},
    )
    assert authed.status_code == 200


def test_analytics_and_security_rules(client: TestClient) -> None:
    an = client.get("/api/analytics/overview?hours=24")
    assert an.status_code == 200
    assert an.json()["total_events"] >= 1

    sec = client.get("/api/security/overview")
    assert sec.status_code == 200
    rules = sec.json()["rules"]
    assert len(rules) >= 9
    rule_id = rules[0]["id"]
    orig_threshold = rules[0]["threshold_value"]
    upd = client.patch(f"/api/security/rules/{rule_id}", json={"threshold_value": orig_threshold + 2})
    assert upd.status_code == 200
    assert upd.json()["threshold_value"] == orig_threshold + 2
