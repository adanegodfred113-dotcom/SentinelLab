"""Seed default detection rules, scenarios, settings, and starter virtual IoT devices."""

from __future__ import annotations

import json
import logging

from sqlalchemy.orm import Session

from app.core.auth import ensure_lan_auth_initialized
from app.models.entities import AppSetting, DetectionRule, Device, SimulationScenario

logger = logging.getLogger("sentinellab.seed")

DEFAULT_RULES = [
    {
        "code": "PORT_SCAN_PATTERN",
        "name": "Port Scan Pattern Detected",
        "category": "RECONNAISSANCE",
        "description": "Triggers when a source probes an unusually high number of distinct ports within the detection window.",
        "severity": "HIGH",
        "threshold_value": 10.0,
        "window_seconds": 60,
        "recommended_action": "Verify whether an authorized network scan is underway; otherwise block or rate-limit the source at the local firewall.",
    },
    {
        "code": "REPEATED_FAILED_LOGIN",
        "name": "Repeated Failed Login Attempts",
        "category": "AUTHENTICATION",
        "description": "Triggers on repeated authentication failures exceeding the configured threshold within a short window.",
        "severity": "HIGH",
        "threshold_value": 5.0,
        "window_seconds": 120,
        "recommended_action": "Inspect account logs, enforce lockout/backoff, rotate weak credentials, and verify source host ownership.",
    },
    {
        "code": "CONNECTION_BURST",
        "name": "Unusual Connection Frequency",
        "category": "TRAFFIC_ANOMALY",
        "description": "Triggers when a host or virtual node opens an elevated burst of concurrent connections.",
        "severity": "MEDIUM",
        "threshold_value": 25.0,
        "window_seconds": 60,
        "recommended_action": "Inspect the owning process or IoT node for retry loops, misconfigurations, or unauthorized background transfers.",
    },
    {
        "code": "DOS_TRAFFIC_PATTERN",
        "name": "High-Volume Flood Pattern",
        "category": "AVAILABILITY",
        "description": "Triggers on synthetic or observed packet/request rates indicative of a denial-of-service flood pattern.",
        "severity": "CRITICAL",
        "threshold_value": 500.0,
        "window_seconds": 30,
        "recommended_action": "Apply rate limiting, isolate the affected segment or virtual gateway queue, and verify service health metrics.",
    },
    {
        "code": "UNEXPECTED_DEVICE",
        "name": "Unexpected Device Appearance",
        "category": "ASSET_DISCOVERY",
        "description": "Triggers when a previously unseen device is discovered on an explicitly authorized local subnet.",
        "severity": "LOW",
        "threshold_value": 1.0,
        "window_seconds": 300,
        "recommended_action": "Confirm device ownership via MAC/hostname, document trusted assets, or investigate unauthorized LAN access.",
    },
    {
        "code": "DNS_FAILURE_BURST",
        "name": "Repeated DNS Resolution Failures",
        "category": "NETWORK_HEALTH",
        "description": "Triggers when repeated DNS lookup failures occur inside the monitoring window.",
        "severity": "MEDIUM",
        "threshold_value": 3.0,
        "window_seconds": 180,
        "recommended_action": "Verify upstream DNS reachability, local DHCP/DNS configuration, or check clients for misconfigured hostnames.",
    },
    {
        "code": "ABNORMAL_SENSOR_VALUE",
        "name": "Abnormal IoT Sensor Reading",
        "category": "IOT_ANOMALY",
        "description": "Triggers when a virtual electronics sensor breaches its configured safe operating threshold.",
        "severity": "MEDIUM",
        "threshold_value": 1.0,
        "window_seconds": 60,
        "recommended_action": "Inspect the sensor parameters, confirm whether fault injection is active, and verify relay interlock response.",
    },
    {
        "code": "COMPROMISED_IOT_BEHAVIOR",
        "name": "Compromised IoT Behaviour Pattern",
        "category": "IOT_SECURITY",
        "description": "Triggers when an IoT node exhibits combined anomalies such as unauthorized relay toggles and unexpected outbound bursts.",
        "severity": "CRITICAL",
        "threshold_value": 1.0,
        "window_seconds": 120,
        "recommended_action": "Quarantine the affected virtual IoT node, inspect gateway forwarding logs, and review actuator command authorization.",
    },
    {
        "code": "SUSPICIOUS_PORT_ACTIVITY",
        "name": "Sensitive Service Port Activity",
        "category": "NETWORK_EXPOSURE",
        "description": "Triggers when active network connections involve commonly targeted or unencrypted service ports (e.g., 23, 445, 3389, 4444).",
        "severity": "LOW",
        "threshold_value": 1.0,
        "window_seconds": 120,
        "recommended_action": "Confirm the owning application is legitimate and consider disabling legacy unencrypted services on untrusted networks.",
    },
]

DEFAULT_SCENARIOS = [
    {
        "code": "port_scan",
        "name": "Port Scanning Behaviour",
        "category": "RECONNAISSANCE",
        "severity": "HIGH",
        "description": "Simulates a sequence of synthetic TCP probe events across 14 service ports targeting the virtual IoT gateway inside an isolated sandbox.",
        "steps": [
            "Initialize synthetic probe source on isolated lab segment (10.200.0.50)",
            "Emit sequential port probe events across ports 21, 22, 23, 80, 443, 445, 502, 1883, 3306, 3389, 5432, 8080, 8443, 9100",
            "Evaluate against PORT_SCAN_PATTERN detection rule",
            "Generate structured evidence and defensive recommendations",
        ],
        "defensive_recommendations": [
            "Restrict management ports (SSH, RDP, SMB) to trusted subnets.",
            "Enable stateful firewall logging and rate-limiting for repeated SYN probes.",
            "Regularly audit open listening services on local endpoints and IoT gateways.",
        ],
    },
    {
        "code": "failed_logins",
        "name": "Repeated Failed Login Attempts",
        "category": "AUTHENTICATION",
        "severity": "HIGH",
        "description": "Generates synthetic authentication failure events against a simulated gateway console to test credential-stuffing detection.",
        "steps": [
            "Emit 8 consecutive failed login attempts targeting Virtual IoT Gateway",
            "Correlate event timestamps inside the 120-second detection window",
            "Trigger REPEATED_FAILED_LOGIN rule with evidence summary",
            "Verify alert lifecycle and defensive guidance",
        ],
        "defensive_recommendations": [
            "Enforce exponential backoff and temporary account lockouts after repeated failures.",
            "Use unique strong passcodes or certificate-based authentication for IoT gateways.",
            "Disable default vendor credentials prior to network deployment.",
        ],
    },
    {
        "code": "connection_burst",
        "name": "Suspicious Connection Bursts",
        "category": "TRAFFIC_ANOMALY",
        "severity": "MEDIUM",
        "description": "Simulates a sudden surge of outbound connection metadata from a virtual smart switch to validate frequency anomaly detection.",
        "steps": [
            "Establish baseline nominal connection rate on Smart Switch node",
            "Emit synthetic burst of 36 rapid outbound connection attempts",
            "Evaluate CONNECTION_BURST threshold rule",
            "Record evidence, uncertainty note, and remediation steps",
        ],
        "defensive_recommendations": [
            "Monitor outbound egress rates for IoT devices with predictable communication schedules.",
            "Inspect devices for firmware bugs or retry storms before attributing malicious intent.",
            "Segment IoT devices into a dedicated VLAN with strict egress allow-lists.",
        ],
    },
    {
        "code": "dos_pattern",
        "name": "Synthetic DoS Traffic Pattern",
        "category": "AVAILABILITY",
        "severity": "CRITICAL",
        "description": "Produces purely synthetic packet-rate telemetry exceeding gateway capacity thresholds without transmitting real attack packets.",
        "steps": [
            "Record baseline gateway queue depth and packet rate",
            "Inject synthetic high-volume traffic metrics (780 req/s equivalent)",
            "Trigger DOS_TRAFFIC_PATTERN rule and alert escalation",
            "Restore nominal queue metrics and produce final summary",
        ],
        "defensive_recommendations": [
            "Configure upstream rate limiting and per-client connection caps.",
            "Use circuit breakers and bounded queues to preserve gateway stability.",
            "Alert operators early on sustained queue depth growth and latency spikes.",
        ],
    },
    {
        "code": "compromised_iot",
        "name": "Compromised IoT Device Behaviour",
        "category": "IOT_SECURITY",
        "severity": "CRITICAL",
        "description": "Models an anomalous virtual IoT device exhibiting unexpected relay toggling, malformed telemetry bursts, and unapproved outbound peer connections.",
        "steps": [
            "Simulate unauthorized state toggle event on Virtual Relay",
            "Emit unusual outbound beacon metadata from Virtual IoT Gateway",
            "Correlate multi-signal anomaly via COMPROMISED_IOT_BEHAVIOR rule",
            "Provide containment and firmware integrity checklist",
        ],
        "defensive_recommendations": [
            "Require signed commands and authenticated sessions for actuator control.",
            "Isolate suspected IoT devices from primary workstations immediately.",
            "Verify firmware integrity and rotate device API keys/certificates.",
        ],
    },
    {
        "code": "abnormal_sensor",
        "name": "Abnormal Sensor Readings",
        "category": "IOT_ANOMALY",
        "severity": "MEDIUM",
        "description": "Injects a controlled thermal spike and elevated humidity swing into the virtual lab sensors to verify alerting and automated relay interlock.",
        "steps": [
            "Inject controlled thermal spike (+22 °C) into primary temperature sensor",
            "Persist anomalous SensorReading records marked SIMULATED",
            "Trigger ABNORMAL_SENSOR_VALUE detection alert",
            "Confirm Virtual Relay safety interlock responds to threshold breach",
        ],
        "defensive_recommendations": [
            "Pair software threshold alerts with hardware failsafe interlocks.",
            "Differentiate sensor drift/faults from genuine environmental excursions using redundant probes.",
            "Log calibration dates and set hysteresis bands to avoid alert flapping.",
        ],
    },
]

DEFAULT_SETTINGS = [
    ("theme", "dark", "appearance", "Interface color theme (dark or light)."),
    ("monitoring_enabled", True, "monitoring", "Enable lightweight live system telemetry sampling."),
    ("monitor_interval_seconds", 3.0, "monitoring", "Live OS telemetry polling interval in seconds."),
    ("authorized_subnet", "", "network", "Explicitly authorized local RFC1918 subnet for discovery (e.g. 192.168.1.0/24)."),
    ("scan_rate_limit_ms", 25, "network", "Conservative delay between subnet probe attempts (ms)."),
    ("sim_tick_seconds", 2.0, "simulation", "Simulation engine update interval in seconds."),
    ("sim_auto_start", True, "simulation", "Automatically run virtual lab telemetry loop on startup."),
    ("alert_cooldown_seconds", 20, "security", "Minimum seconds between duplicate alerts for the same rule and device."),
    ("notifications_enabled", True, "notifications", "Enable real-time WebSocket toast notifications for HIGH/CRITICAL alerts."),
    ("retention_days", 30, "storage", "Number of days to retain historical sensor readings and observations."),
    ("remote_auth_required", True, "security", "Require pairing passcode authentication for non-loopback LAN clients."),
]

DEFAULT_VIRTUAL_DEVICES = [
    {
        "id": "vdev-temp-01",
        "name": "Lab Rack Temp Sensor",
        "device_type": "temperature_sensor",
        "ip_address": "10.200.0.11",
        "mac_address": "02:53:4C:00:00:11",
        "hostname": "sim-temp-rack01.lab",
        "vendor": "SentinelLab Virtual",
        "config": {
            "unit": "°C",
            "baseline": 24.5,
            "current_value": 24.5,
            "drift_rate": 0.15,
            "noise": 0.35,
            "min_threshold": 15.0,
            "max_threshold": 36.0,
            "linked_relay_id": "vdev-relay-01",
            "manual_override": None,
        },
    },
    {
        "id": "vdev-hum-01",
        "name": "Server Closet Humidity",
        "device_type": "humidity_sensor",
        "ip_address": "10.200.0.12",
        "mac_address": "02:53:4C:00:00:12",
        "hostname": "sim-hum-closet01.lab",
        "vendor": "SentinelLab Virtual",
        "config": {
            "unit": "%RH",
            "baseline": 48.0,
            "current_value": 48.0,
            "noise": 1.1,
            "min_threshold": 25.0,
            "max_threshold": 75.0,
            "manual_override": None,
        },
    },
    {
        "id": "vdev-motion-01",
        "name": "Entry Corridor PIR",
        "device_type": "motion_detector",
        "ip_address": "10.200.0.13",
        "mac_address": "02:53:4C:00:00:13",
        "hostname": "sim-pir-entry01.lab",
        "vendor": "SentinelLab Virtual",
        "config": {
            "unit": "events",
            "current_value": 0.0,
            "trigger_probability": 0.12,
            "max_threshold": 0.5,
            "manual_override": None,
        },
    },
    {
        "id": "vdev-light-01",
        "name": "Ambient Lux Sensor",
        "device_type": "light_sensor",
        "ip_address": "10.200.0.14",
        "mac_address": "02:53:4C:00:00:14",
        "hostname": "sim-lux-bay01.lab",
        "vendor": "SentinelLab Virtual",
        "config": {
            "unit": "lux",
            "baseline": 340.0,
            "current_value": 340.0,
            "noise": 18.0,
            "min_threshold": 40.0,
            "max_threshold": 900.0,
            "manual_override": None,
        },
    },
    {
        "id": "vdev-relay-01",
        "name": "Cooling Fan Relay",
        "device_type": "virtual_relay",
        "ip_address": "10.200.0.15",
        "mac_address": "02:53:4C:00:00:15",
        "hostname": "sim-relay-fan01.lab",
        "vendor": "SentinelLab Virtual",
        "config": {
            "unit": "state",
            "state": "OFF",
            "current_value": 0.0,
            "auto_interlock": True,
            "source_sensor_id": "vdev-temp-01",
            "trip_threshold": 36.0,
        },
    },
    {
        "id": "vdev-switch-01",
        "name": "Bench Smart Switch",
        "device_type": "smart_switch",
        "ip_address": "10.200.0.16",
        "mac_address": "02:53:4C:00:00:16",
        "hostname": "sim-switch-bench01.lab",
        "vendor": "SentinelLab Virtual",
        "config": {
            "unit": "W",
            "state": "ON",
            "nominal_watts": 42.0,
            "current_value": 42.0,
            "max_threshold": 120.0,
        },
    },
    {
        "id": "vdev-gw-01",
        "name": "Virtual IoT Gateway",
        "device_type": "virtual_gateway",
        "ip_address": "10.200.0.1",
        "mac_address": "02:53:4C:00:00:01",
        "hostname": "sim-gw-core01.lab",
        "vendor": "SentinelLab Virtual",
        "config": {
            "unit": "pkt/s",
            "baseline": 18.0,
            "current_value": 18.0,
            "noise": 3.0,
            "max_threshold": 200.0,
            "queue_depth": 4,
            "connected_nodes": 6,
            "manual_override": None,
        },
    },
]


def seed_database(db: Session) -> None:
    """Idempotently seed rules, scenarios, settings, LAN auth keys, and starter virtual devices."""
    for rule_data in DEFAULT_RULES:
        if db.query(DetectionRule).filter_by(code=rule_data["code"]).first() is None:
            db.add(DetectionRule(**rule_data))

    for sc_data in DEFAULT_SCENARIOS:
        if db.query(SimulationScenario).filter_by(code=sc_data["code"]).first() is None:
            db.add(
                SimulationScenario(
                    code=sc_data["code"],
                    name=sc_data["name"],
                    category=sc_data["category"],
                    severity=sc_data["severity"],
                    description=sc_data["description"],
                    steps_json=json.dumps(sc_data["steps"]),
                    defensive_recommendations_json=json.dumps(sc_data["defensive_recommendations"]),
                )
            )

    for key, value, category, description in DEFAULT_SETTINGS:
        if db.get(AppSetting, key) is None:
            db.add(
                AppSetting(
                    key=key,
                    value_json=json.dumps(value),
                    category=category,
                    description=description,
                )
            )

    # Seed starter virtual electronics devices only if no virtual devices exist yet.
    if db.query(Device).filter_by(is_virtual=True).count() == 0:
        for dev in DEFAULT_VIRTUAL_DEVICES:
            db.add(
                Device(
                    id=dev["id"],
                    name=dev["name"],
                    device_type=dev["device_type"],
                    source="SIMULATED",
                    is_virtual=True,
                    status="ONLINE",
                    ip_address=dev["ip_address"],
                    mac_address=dev["mac_address"],
                    hostname=dev["hostname"],
                    vendor=dev["vendor"],
                    config_json=json.dumps(dev["config"]),
                )
            )

    db.commit()
    ensure_lan_auth_initialized(db)
    logger.info("Database seed verification complete.")
