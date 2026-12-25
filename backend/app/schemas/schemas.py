"""Pydantic schemas for SentinelLab REST API validation."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

DataSource = Literal["SIMULATED", "LIVE", "TEST"]
Severity = Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
AlertStatus = Literal["OPEN", "ACKNOWLEDGED", "RESOLVED"]
DeviceType = Literal[
    "temperature_sensor",
    "humidity_sensor",
    "motion_detector",
    "light_sensor",
    "virtual_relay",
    "smart_switch",
    "virtual_gateway",
]


class LoginRequest(BaseModel):
    passcode: str = Field(..., min_length=4, max_length=64)
    client_label: str = Field(default="mobile-browser", max_length=64)


class PasscodeUpdateRequest(BaseModel):
    new_passcode: str = Field(..., min_length=6, max_length=64)


class DeviceCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    device_type: DeviceType
    ip_address: str | None = Field(default=None, max_length=64)
    hostname: str | None = Field(default=None, max_length=255)
    config: dict[str, Any] = Field(default_factory=dict)


class DeviceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    status: str | None = Field(default=None, max_length=24)
    config: dict[str, Any] | None = None


class SensorOverrideRequest(BaseModel):
    value: float | None = None
    state: Literal["ON", "OFF"] | None = None
    anomaly: bool = False
    clear_override: bool = False


class PingRequest(BaseModel):
    target: str = Field(..., min_length=1, max_length=253)
    count: int = Field(default=3, ge=1, le=6)


class DnsTestRequest(BaseModel):
    hostname: str = Field(..., min_length=1, max_length=253)


class SubnetScanRequest(BaseModel):
    subnet: str = Field(..., min_length=7, max_length=32)
    authorized: bool = Field(..., description="Explicit user authorization to scan this local subnet.")
    max_hosts: int = Field(default=64, ge=1, le=254)


class DetectionRuleUpdateRequest(BaseModel):
    enabled: bool | None = None
    severity: Severity | None = None
    threshold_value: float | None = Field(default=None, ge=0.0)
    window_seconds: int | None = Field(default=None, ge=10, le=86400)


class AlertStatusUpdateRequest(BaseModel):
    status: AlertStatus


class SettingUpdateRequest(BaseModel):
    value: Any


class SettingsBulkUpdateRequest(BaseModel):
    updates: dict[str, Any]


class ReportCreateRequest(BaseModel):
    title: str = Field(default="SentinelLab Operations Report", min_length=3, max_length=180)
    format: Literal["PDF", "CSV", "JSON"] = "PDF"
    period_hours: int = Field(default=24, ge=1, le=720)


class EventOut(BaseModel):
    id: str
    event_code: str
    timestamp: datetime
    category: str
    severity: str
    source: str
    title: str
    description: str
    evidence: dict[str, Any]
    uncertainty_note: str
    detection_rule_code: str | None
    device_id: str | None
    recommended_action: str
    status: str
    acknowledged_at: datetime | None
    resolved_at: datetime | None
