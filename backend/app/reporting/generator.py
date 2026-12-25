"""Real downloadable report generation (PDF, CSV, JSON) from SQLite data."""

from __future__ import annotations

import csv
import io
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    Device,
    DiagnosticResult,
    ReportRecord,
    SecurityEvent,
    SimulationSession,
)

logger = logging.getLogger("sentinellab.reports")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _gather_report_data(db: Session, period_hours: int) -> dict[str, Any]:
    now = _utcnow()
    since = now - timedelta(hours=period_hours)

    devices = db.query(Device).order_by(Device.source.asc(), Device.name.asc()).all()
    events = (
        db.query(SecurityEvent)
        .filter(SecurityEvent.timestamp >= since)
        .order_by(SecurityEvent.timestamp.desc())
        .all()
    )
    diagnostics = (
        db.query(DiagnosticResult)
        .filter(DiagnosticResult.executed_at >= since)
        .order_by(DiagnosticResult.executed_at.desc())
        .limit(50)
        .all()
    )
    sessions = (
        db.query(SimulationSession)
        .order_by(SimulationSession.started_at.desc())
        .limit(20)
        .all()
    )

    sev_counts = {"INFO": 0, "LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    src_counts = {"LIVE": 0, "SIMULATED": 0, "TEST": 0}
    for ev in events:
        if ev.severity in sev_counts:
            sev_counts[ev.severity] += 1
        src_counts[ev.source] = src_counts.get(ev.source, 0) + 1

    recommendations: list[str] = []
    for ev in events:
        if ev.recommended_action and ev.recommended_action not in recommendations:
            recommendations.append(ev.recommended_action)
        if len(recommendations) >= 8:
            break
    if not recommendations:
        recommendations.append("Continue regular monitoring and keep detection rules updated.")

    return {
        "generated_at": now.isoformat(),
        "period_hours": period_hours,
        "period_start": since.isoformat(),
        "devices": [
            {
                "id": d.id,
                "name": d.name,
                "type": d.device_type,
                "source": d.source,
                "status": d.status,
                "ip_address": d.ip_address,
                "mac_address": d.mac_address,
                "hostname": d.hostname,
            }
            for d in devices
        ],
        "events": [
            {
                "event_code": e.event_code,
                "timestamp": e.timestamp.isoformat(),
                "severity": e.severity,
                "source": e.source,
                "category": e.category,
                "title": e.title,
                "status": e.status,
                "detection_rule": e.detection_rule_code,
                "recommended_action": e.recommended_action,
            }
            for e in events
        ],
        "severity_distribution": sev_counts,
        "source_distribution": src_counts,
        "diagnostics": [
            {
                "check_type": d.check_type,
                "target": d.target,
                "success": d.success,
                "latency_ms": d.latency_ms,
                "packet_loss_pct": d.packet_loss_pct,
                "source": d.source,
                "executed_at": d.executed_at.isoformat(),
            }
            for d in diagnostics
        ],
        "simulation_sessions": [
            {
                "name": s.name,
                "mode": s.mode,
                "status": s.status,
                "events_generated": s.events_generated,
                "alerts_triggered": s.alerts_triggered,
                "started_at": s.started_at.isoformat() if s.started_at else None,
            }
            for s in sessions
        ],
        "recommendations": recommendations,
    }


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _write_csv(path: Path, payload: dict[str, Any]) -> None:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["Event Code", "Timestamp", "Severity", "Source", "Category", "Title", "Status", "Rule", "Recommended Action"]
    )
    for ev in payload["events"]:
        writer.writerow(
            [
                ev["event_code"],
                ev["timestamp"],
                ev["severity"],
                ev["source"],
                ev["category"],
                ev["title"],
                ev["status"],
                ev["detection_rule"] or "",
                ev["recommended_action"],
            ]
        )
    path.write_text(buf.getvalue(), encoding="utf-8-sig")


def _write_pdf(path: Path, title: str, payload: dict[str, Any]) -> None:
    doc = SimpleDocTemplate(
        str(path),
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "SLTitle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "SLH2",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#0369a1"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle("SLBody", parent=styles["Normal"], fontSize=9, leading=13)

    story: list[Any] = [
        Paragraph(f"SentinelLab — {title}", title_style),
        Paragraph(
            f"Generated: {payload['generated_at']} | Window: Last {payload['period_hours']} hour(s) | "
            f"Live Events: {payload['source_distribution'].get('LIVE', 0)} | "
            f"Simulated Events: {payload['source_distribution'].get('SIMULATED', 0)}",
            body_style,
        ),
        Spacer(1, 10),
    ]

    # Severity summary table
    story.append(Paragraph("Severity Distribution", h2_style))
    sev = payload["severity_distribution"]
    sev_table = Table(
        [
            ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"],
            [sev["CRITICAL"], sev["HIGH"], sev["MEDIUM"], sev["LOW"], sev["INFO"]],
        ],
        colWidths=[1.35 * inch] * 5,
    )
    sev_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(sev_table)

    # Devices observed
    story.append(Paragraph(f"Observed & Virtual Devices ({len(payload['devices'])})", h2_style))
    if payload["devices"]:
        dev_rows = [["Name", "Type", "Source", "IP", "Status"]]
        for d in payload["devices"][:20]:
            dev_rows.append([d["name"][:28], d["type"], d["source"], d["ip_address"] or "N/A", d["status"]])
        dev_table = Table(dev_rows, colWidths=[2.1 * inch, 1.4 * inch, 0.95 * inch, 1.2 * inch, 0.95 * inch])
        dev_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(dev_table)
    else:
        story.append(Paragraph("No devices recorded.", body_style))

    # Security events
    story.append(Paragraph(f"Security Events ({len(payload['events'])})", h2_style))
    if payload["events"]:
        ev_rows = [["Code", "Severity", "Source", "Title", "Status"]]
        for ev in payload["events"][:25]:
            ev_rows.append([ev["event_code"], ev["severity"], ev["source"], ev["title"][:36], ev["status"]])
        ev_table = Table(ev_rows, colWidths=[1.35 * inch, 0.75 * inch, 0.85 * inch, 2.7 * inch, 0.95 * inch])
        ev_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(ev_table)
    else:
        story.append(Paragraph("No security events recorded in the selected monitoring period.", body_style))

    # Diagnostics
    story.append(Paragraph(f"Network Diagnostics ({len(payload['diagnostics'])})", h2_style))
    if payload["diagnostics"]:
        diag_rows = [["Type", "Target", "Result", "Latency (ms)", "Loss %"]]
        for dg in payload["diagnostics"][:12]:
            diag_rows.append(
                [
                    dg["check_type"],
                    dg["target"][:26],
                    "OK" if dg["success"] else "FAIL",
                    f"{dg['latency_ms']:.1f}" if dg["latency_ms"] is not None else "N/A",
                    f"{dg['packet_loss_pct']:.0f}%" if dg["packet_loss_pct"] is not None else "N/A",
                ]
            )
        diag_table = Table(diag_rows, colWidths=[0.9 * inch, 2.2 * inch, 0.9 * inch, 1.3 * inch, 1.3 * inch])
        diag_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(diag_table)
    else:
        story.append(Paragraph("No live network diagnostics executed in this window.", body_style))

    # Recommendations
    story.append(Paragraph("Defensive Recommendations", h2_style))
    for rec in payload["recommendations"]:
        story.append(Paragraph(f"• {rec}", body_style))

    doc.build(story)


def generate_report(db: Session, *, title: str, fmt: str, period_hours: int) -> ReportRecord:
    payload = _gather_report_data(db, period_hours)
    stamp = _utcnow().strftime("%Y%m%d_%H%M%S")
    ext = fmt.lower()
    filename = f"sentinellab_report_{stamp}.{ext}"
    out_path = settings.reports_dir / filename

    if fmt == "PDF":
        _write_pdf(out_path, title, payload)
    elif fmt == "CSV":
        _write_csv(out_path, payload)
    elif fmt == "JSON":
        _write_json(out_path, payload)
    else:
        raise ValueError(f"Unsupported report format: {fmt}")

    size_bytes = out_path.stat().st_size if out_path.exists() else 0
    rec = ReportRecord(
        title=title,
        format=fmt,
        period_hours=period_hours,
        file_path=str(out_path),
        size_bytes=size_bytes,
        summary_json=json.dumps(
            {
                "device_count": len(payload["devices"]),
                "event_count": len(payload["events"]),
                "diagnostic_count": len(payload["diagnostics"]),
                "severity_distribution": payload["severity_distribution"],
                "source_distribution": payload["source_distribution"],
            }
        ),
        created_at=_utcnow(),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    logger.info("Generated %s report %s (%d bytes)", fmt, filename, size_bytes)
    return rec
