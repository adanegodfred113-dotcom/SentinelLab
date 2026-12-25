"""Lightweight authentication for remote LAN (mobile) access.

Loopback clients (the local laptop browser) are treated as local operators.
Non-loopback LAN clients (such as a phone on Wi-Fi) must authenticate using
a pairing passcode stored in SQLite (randomly generated on first boot, never
hardcoded) and receive a short-lived HMAC-SHA256 signed session token.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import secrets
import time
from typing import Any

from fastapi import HTTPException, Request, WebSocket, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import AppSetting

TOKEN_TTL_SECONDS = 60 * 60 * 12  # 12 hours


def _is_loopback_ip(raw_ip: str | None) -> bool:
    if not raw_ip:
        return True
    cleaned = raw_ip.strip().split("%")[0]
    if cleaned in ("localhost", "testclient"):
        return True
    try:
        return ipaddress.ip_address(cleaned).is_loopback
    except ValueError:
        return False


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_hop = forwarded.split(",")[0].strip()
        if first_hop:
            return first_hop
    return request.client.host if request.client else ""


def is_local_request(request: Request) -> bool:
    peer_ip = request.client.host if request.client else ""
    if not _is_loopback_ip(peer_ip):
        return False
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_hop = forwarded.split(",")[0].strip()
        return _is_loopback_ip(first_hop)
    return True


def is_local_websocket(websocket: WebSocket) -> bool:
    peer_ip = websocket.client.host if websocket.client else ""
    if not _is_loopback_ip(peer_ip):
        return False
    forwarded = websocket.headers.get("x-forwarded-for")
    if forwarded:
        first_hop = forwarded.split(",")[0].strip()
        return _is_loopback_ip(first_hop)
    return True


def _get_or_create_secret(db: Session, key: str, default_value: str) -> str:
    row = db.get(AppSetting, key)
    if row is not None:
        try:
            val = json.loads(row.value_json)
            if isinstance(val, str) and val:
                return val
        except json.JSONDecodeError:
            pass
    db.merge(
        AppSetting(
            key=key,
            value_json=json.dumps(default_value),
            category="security",
            description="Internal authentication configuration (managed automatically).",
        )
    )
    db.commit()
    return default_value


def _hash_passcode(passcode: str, salt_hex: str) -> str:
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        passcode.encode("utf-8"),
        bytes.fromhex(salt_hex),
        iterations=120_000,
    )
    return derived.hex()


def ensure_lan_auth_initialized(db: Session) -> None:
    """Create signing secret and initial random LAN pairing passcode if absent."""
    _get_or_create_secret(db, "_auth_signing_key", secrets.token_hex(32))

    existing_hash = db.get(AppSetting, "_auth_passcode_hash")
    if existing_hash is None:
        passcode = settings.lan_passcode.strip() or f"{secrets.randbelow(900000) + 100000}"
        set_lan_passcode(db, passcode)


def set_lan_passcode(db: Session, new_passcode: str) -> str:
    cleaned = new_passcode.strip()
    if len(cleaned) < 6:
        raise ValueError("LAN passcode must be at least 6 characters.")
    salt = secrets.token_hex(16)
    digest = _hash_passcode(cleaned, salt)
    db.merge(
        AppSetting(
            key="_auth_passcode_salt",
            value_json=json.dumps(salt),
            category="security",
            description="PBKDF2 salt for remote LAN access passcode.",
        )
    )
    db.merge(
        AppSetting(
            key="_auth_passcode_hash",
            value_json=json.dumps(digest),
            category="security",
            description="PBKDF2 hash for remote LAN access passcode.",
        )
    )
    # Also store the local-only display copy so the laptop operator can pair their phone.
    db.merge(
        AppSetting(
            key="_auth_passcode_local_display",
            value_json=json.dumps(cleaned),
            category="security",
            description="Local-only pairing passcode displayed exclusively on loopback requests.",
        )
    )
    db.commit()
    return cleaned


def get_local_pairing_passcode(db: Session) -> str | None:
    row = db.get(AppSetting, "_auth_passcode_local_display")
    if row is None:
        return None
    try:
        val = json.loads(row.value_json)
        return val if isinstance(val, str) else None
    except json.JSONDecodeError:
        return None


def verify_lan_passcode(db: Session, passcode: str) -> bool:
    salt_row = db.get(AppSetting, "_auth_passcode_salt")
    hash_row = db.get(AppSetting, "_auth_passcode_hash")
    if not salt_row or not hash_row:
        return False
    try:
        salt = json.loads(salt_row.value_json)
        expected = json.loads(hash_row.value_json)
    except json.JSONDecodeError:
        return False
    candidate = _hash_passcode(passcode.strip(), salt)
    return hmac.compare_digest(candidate, expected)


def create_session_token(db: Session, client_label: str = "lan-client") -> tuple[str, int]:
    key = _get_or_create_secret(db, "_auth_signing_key", secrets.token_hex(32))
    expires_at = int(time.time()) + TOKEN_TTL_SECONDS
    payload: dict[str, Any] = {
        "sub": client_label,
        "exp": expires_at,
        "jti": secrets.token_hex(8),
    }
    encoded = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii").rstrip("=")
    sig = hmac.new(key.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{encoded}.{sig_b64}", expires_at


def verify_session_token(db: Session, token: str | None) -> bool:
    if not token or "." not in token:
        return False
    encoded, sig_b64 = token.split(".", 1)
    key_row = db.get(AppSetting, "_auth_signing_key")
    if key_row is None:
        return False
    try:
        key = json.loads(key_row.value_json)
        expected_sig = hmac.new(key.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return False
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        return int(payload.get("exp", 0)) > int(time.time())
    except Exception:
        return False


def extract_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return request.query_params.get("token")


def is_remote_auth_required(db: Session) -> bool:
    row = db.get(AppSetting, "remote_auth_required")
    if row is None:
        return True
    try:
        return bool(json.loads(row.value_json))
    except json.JSONDecodeError:
        return True


def require_access(request: Request, db: Session) -> None:
    """Enforce authentication for non-loopback LAN clients."""
    if is_local_request(request):
        return
    if not is_remote_auth_required(db):
        return
    token = extract_bearer_token(request)
    if not verify_session_token(db, token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Remote LAN authentication required. Sign in with the pairing passcode shown on the laptop Settings page.",
            headers={"WWW-Authenticate": "Bearer"},
        )
