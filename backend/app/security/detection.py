"""Rule-based defensive cybersecurity detection engine for SentinelLab.

Evaluates both LIVE network observations and SIMULATED/TEST events without
conflating their sources. Every generated alert includes structured evidence,
an uncertainty note, detection rule metadata, and a defensive recommendation.
"""

from __future__ import annotations

import json
import logging
import secrets
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import AppSetting, DetectionRule, SecurityEvent

logger = logging.getLogger("sentinellab.detection")

HIGH_RISK_PORTS = {
    23: "Telnet (unencrypted remote shell)",
    445: "SMB (file sharing; frequent lateral movement target)",
    3389: "RDP (remote desktop exposure)",
    4444: "Common reverse-shell / debugging listener port",
    5900: "VNC (remote desktop, often weakly secured)",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _generate_event_code(source: str) -> str:
    prefix = {"LIVE": "LV", "SIMULATED": "SM", "TEST": "TS"}.get(source, "EV")
    stamp = _utcnow().strftime("%H%M%S")
    return f"SL-{prefix}-{stamp}-{secrets.token_hex(2).upper()}"


def serialize_event(ev: SecurityEvent) -> dict[str, Any]:
    try:
        evidence = json.loads(ev.evidence_json) if ev.evidence_json else {}
    except json.JSONDecodeError:
        evidence = {"raw": ev.evidence_json}
    return {
        "id": ev.id,
        "event_code": ev.event_code,
        "timestamp": ev.timestamp.isoformat() if ev.timestamp else None,
        "category": ev.category,
        "severity": ev.severity,
        "source": ev.source,
        "title": ev.title,
        "description": ev.description,
        "evidence": evidence,
        "uncertainty_note": ev.uncertainty_note,
        "detection_rule_code": ev.detection_rule_code,
        "device_id": ev.device_id,
        "recommended_action": ev.recommended_action,
        "status": ev.status,
        "acknowledged_at": ev.acknowledged_at.isoformat() if ev.acknowledged_at else None,
        "resolved_at": ev.resolved_at.isoformat() if ev.resolved_at else None,
    }


class DetectionEngine:
    """Stateful rule-based detector supporting cooldowns and sliding windows."""

    def __init__(self) -> None:
        self._port_history: dict[str, deque[tuple[float, int]]] = defaultdict(deque)
        self._failed_logins: dict[str, deque[float]] = defaultdict(deque)
        self._dns_failures: deque[float] = deque()
        self._cooldowns: dict[tuple[str, str], float] = {}

    def _get_cooldown_seconds(self, db: Session) -> int:
        row = db.get(AppSetting, "alert_cooldown_seconds")
        if row is None:
            return 20
        try:
            return max(1, int(json.loads(row.value_json)))
        except (ValueError, TypeError, json.JSONDecodeError):
            return 20

    def _is_on_cooldown(self, db: Session, rule_code: str, scope_key: str, bypass: bool = False) -> bool:
        if bypass:
            return False
        now_ts = _utcnow().timestamp()
        cooldown = self._get_cooldown_seconds(db)
        last_ts = self._cooldowns.get((rule_code, scope_key), 0.0)
        if now_ts - last_ts < cooldown:
            return True
        self._cooldowns[(rule_code, scope_key)] = now_ts
        return False

    def create_event(
        self,
        db: Session,
        *,
        rule_code: str | None,
        source: str,
        title: str,
        description: str,
        evidence: dict[str, Any],
        uncertainty_note: str,
        device_id: str | None = None,
        category_override: str | None = None,
        severity_override: str | None = None,
        action_override: str | None = None,
        bypass_cooldown: bool = False,
    ) -> SecurityEvent | None:
        rule = db.query(DetectionRule).filter_by(code=rule_code).first() if rule_code else None
        if rule is not None and not rule.enabled:
            return None

        scope_key = f"{source}:{device_id or evidence.get('source_ip', 'global')}"
        if rule_code and self._is_on_cooldown(db, rule_code, scope_key, bypass=bypass_cooldown):
            return None

        ev = SecurityEvent(
            event_code=_generate_event_code(source),
            timestamp=_utcnow(),
            category=category_override or (rule.category if rule else "GENERAL"),
            severity=severity_override or (rule.severity if rule else "INFO"),
            source=source,
            title=title,
            description=description,
            evidence_json=json.dumps(evidence),
            uncertainty_note=uncertainty_note,
            detection_rule_id=rule.id if rule else None,
            detection_rule_code=rule.code if rule else rule_code,
            device_id=device_id,
            recommended_action=action_override
            or (rule.recommended_action if rule else "Review event evidence and document findings."),
            status="OPEN",
        )
        db.add(ev)
        db.commit()
        db.refresh(ev)
        logger.info("Detection alert created: %s [%s/%s] %s", ev.event_code, ev.source, ev.severity, ev.title)
        return ev

    def evaluate_sensor_reading(
        self,
        db: Session,
        *,
        device_id: str,
        device_name: str,
        metric: str,
        value: float,
        unit: str,
        min_threshold: float | None,
        max_threshold: float | None,
        source: str = "SIMULATED",
        is_manual_anomaly: bool = False,
    ) -> SecurityEvent | None:
        rule = db.query(DetectionRule).filter_by(code="ABNORMAL_SENSOR_VALUE").first()
        if not rule or not rule.enabled:
            return None

        breach = None
        if max_threshold is not None and value > max_threshold:
            breach = f"above maximum threshold ({max_threshold} {unit})"
        elif min_threshold is not None and value < min_threshold:
            breach = f"below minimum threshold ({min_threshold} {unit})"

        if breach is None and not is_manual_anomaly:
            return None

        severity = "HIGH" if is_manual_anomaly or (max_threshold and value > max_threshold * 1.25) else rule.severity
        return self.create_event(
            db,
            rule_code="ABNORMAL_SENSOR_VALUE",
            source=source,
            device_id=device_id,
            severity_override=severity,
            title=f"Abnormal {metric} on {device_name}",
            description=f"{device_name} reported {value:.2f} {unit}, which is {breach or 'flagged as a controlled anomaly'}.",
            evidence={
                "device_name": device_name,
                "metric": metric,
                "value": round(value, 2),
                "unit": unit,
                "min_threshold": min_threshold,
                "max_threshold": max_threshold,
                "manual_injection": is_manual_anomaly,
            },
            uncertainty_note=(
                "An out-of-range sensor reading may indicate environmental drift, a calibration fault, "
                "or simulated anomaly injection rather than malicious tampering."
            ),
            bypass_cooldown=is_manual_anomaly,
        )

    def evaluate_port_probe(
        self,
        db: Session,
        *,
        source_ip: str,
        target_ip: str,
        port: int,
        source: str = "SIMULATED",
        device_id: str | None = None,
        bypass_cooldown: bool = False,
    ) -> SecurityEvent | None:
        rule = db.query(DetectionRule).filter_by(code="PORT_SCAN_PATTERN").first()
        if not rule or not rule.enabled:
            return None
        now_ts = _utcnow().timestamp()
        history = self._port_history[source_ip]
        history.append((now_ts, port))
        cutoff = now_ts - rule.window_seconds
        while history and history[0][0] < cutoff:
            history.popleft()
        distinct_ports = sorted({p for _, p in history})
        if len(distinct_ports) < int(rule.threshold_value):
            return None
        return self.create_event(
            db,
            rule_code="PORT_SCAN_PATTERN",
            source=source,
            device_id=device_id,
            title=f"Port scan pattern from {source_ip}",
            description=(
                f"Observed {len(distinct_ports)} distinct destination ports probed on {target_ip} "
                f"by {source_ip} within {rule.window_seconds}s (threshold: {int(rule.threshold_value)})."
            ),
            evidence={
                "source_ip": source_ip,
                "target_ip": target_ip,
                "distinct_port_count": len(distinct_ports),
                "ports": distinct_ports[:25],
                "window_seconds": rule.window_seconds,
            },
            uncertainty_note=(
                "Multi-port connection attempts can originate from legitimate asset discovery, "
                "health checks, or vulnerability scanners; confirm authorization before escalating."
            ),
            bypass_cooldown=bypass_cooldown,
        )

    def evaluate_failed_login(
        self,
        db: Session,
        *,
        source_ip: str,
        target_service: str,
        username: str,
        source: str = "SIMULATED",
        device_id: str | None = None,
        bypass_cooldown: bool = False,
    ) -> SecurityEvent | None:
        rule = db.query(DetectionRule).filter_by(code="REPEATED_FAILED_LOGIN").first()
        if not rule or not rule.enabled:
            return None
        now_ts = _utcnow().timestamp()
        key = f"{source_ip}:{target_service}"
        dq = self._failed_logins[key]
        dq.append(now_ts)
        cutoff = now_ts - rule.window_seconds
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) < int(rule.threshold_value):
            return None
        return self.create_event(
            db,
            rule_code="REPEATED_FAILED_LOGIN",
            source=source,
            device_id=device_id,
            title=f"Repeated failed logins on {target_service}",
            description=(
                f"{len(dq)} failed authentication attempts recorded from {source_ip} "
                f"against {target_service} (last account: '{username}') within {rule.window_seconds}s."
            ),
            evidence={
                "source_ip": source_ip,
                "target_service": target_service,
                "last_username": username,
                "attempt_count": len(dq),
                "window_seconds": rule.window_seconds,
            },
            uncertainty_note=(
                "Repeated authentication failures may result from a mistyped password or misconfigured "
                "client script rather than an intentional brute-force attempt."
            ),
            bypass_cooldown=bypass_cooldown,
        )

    def evaluate_dns_failure(
        self,
        db: Session,
        *,
        hostname: str,
        error: str,
        source: str = "LIVE",
    ) -> SecurityEvent | None:
        rule = db.query(DetectionRule).filter_by(code="DNS_FAILURE_BURST").first()
        if not rule or not rule.enabled:
            return None
        now_ts = _utcnow().timestamp()
        self._dns_failures.append(now_ts)
        cutoff = now_ts - rule.window_seconds
        while self._dns_failures and self._dns_failures[0] < cutoff:
            self._dns_failures.popleft()
        if len(self._dns_failures) < int(rule.threshold_value):
            return None
        return self.create_event(
            db,
            rule_code="DNS_FAILURE_BURST",
            source=source,
            title="Repeated DNS resolution failures",
            description=(
                f"{len(self._dns_failures)} DNS resolution failures occurred within "
                f"{rule.window_seconds}s (latest target: {hostname})."
            ),
            evidence={
                "hostname": hostname,
                "failure_count": len(self._dns_failures),
                "error": error,
                "window_seconds": rule.window_seconds,
            },
            uncertainty_note=(
                "DNS failures frequently indicate offline connectivity, ISP/router issues, "
                "or mistyped domains rather than suspicious activity."
            ),
        )

    def evaluate_new_live_device(
        self,
        db: Session,
        *,
        device_id: str,
        ip_address: str,
        mac_address: str | None,
        hostname: str | None,
        subnet: str,
    ) -> SecurityEvent | None:
        return self.create_event(
            db,
            rule_code="UNEXPECTED_DEVICE",
            source="LIVE",
            device_id=device_id,
            title=f"New device discovered: {ip_address}",
            description=(
                f"Previously unseen host {hostname or ip_address} ({mac_address or 'MAC unavailable'}) "
                f"was observed during an authorized scan of {subnet}."
            ),
            evidence={
                "ip_address": ip_address,
                "mac_address": mac_address,
                "hostname": hostname,
                "subnet": subnet,
            },
            uncertainty_note=(
                "New devices on a local network are often legitimate phones, laptops, or IoT devices "
                "using DHCP/randomized MAC addresses; verify ownership before flagging as rogue."
            ),
            bypass_cooldown=True,
        )

    def evaluate_connection_sample(
        self,
        db: Session,
        *,
        connections: list[dict[str, Any]],
        source: str = "LIVE",
    ) -> list[SecurityEvent]:
        """Inspect real OS TCP/UDP connections for high-frequency bursts or sensitive ports."""
        alerts: list[SecurityEvent] = []
        rule_burst = db.query(DetectionRule).filter_by(code="CONNECTION_BURST").first()
        if rule_burst and rule_burst.enabled and len(connections) >= int(rule_burst.threshold_value) * 3:
            ev = self.create_event(
                db,
                rule_code="CONNECTION_BURST",
                source=source,
                title=f"Elevated active connection count ({len(connections)})",
                description=(
                    f"Host reported {len(connections)} active TCP/UDP sockets, above the baseline "
                    f"reference threshold ({int(rule_burst.threshold_value) * 3})."
                ),
                evidence={
                    "active_connections": len(connections),
                    "reference_threshold": int(rule_burst.threshold_value) * 3,
                },
                uncertainty_note=(
                    "Modern web browsers and cloud-sync tools routinely maintain dozens of concurrent "
                    "sockets; review owning processes before assuming abnormal behavior."
                ),
            )
            if ev:
                alerts.append(ev)

        risky_found: list[dict[str, Any]] = []
        for conn in connections:
            rport = conn.get("remote_port")
            lport = conn.get("local_port")
            matched_port = rport if rport in HIGH_RISK_PORTS else (lport if lport in HIGH_RISK_PORTS else None)
            if matched_port is not None:
                risky_found.append(
                    {
                        "port": matched_port,
                        "service": HIGH_RISK_PORTS[matched_port],
                        "remote_addr": conn.get("remote_addr"),
                        "status": conn.get("status"),
                        "pid": conn.get("pid"),
                    }
                )
        if risky_found:
            ev = self.create_event(
                db,
                rule_code="SUSPICIOUS_PORT_ACTIVITY",
                source=source,
                title=f"Sensitive service port observed (port {risky_found[0]['port']})",
                description=(
                    f"Detected {len(risky_found)} socket(s) involving commonly targeted ports "
                    f"({', '.join(str(x['port']) for x in risky_found[:4])})."
                ),
                evidence={"matches": risky_found[:10]},
                uncertainty_note=(
                    "Windows file sharing (445) and Remote Desktop (3389) are standard OS services "
                    "and are not malicious on their own; verify whether exposure is intentional."
                ),
            )
            if ev:
                alerts.append(ev)
        return alerts

    def reset_state(self) -> None:
        self._port_history.clear()
        self._failed_logins.clear()
        self._dns_failures.clear()
        self._cooldowns.clear()


detection_engine = DetectionEngine()
