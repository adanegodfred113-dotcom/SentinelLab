"""Authentication routes for remote LAN (mobile) access."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.auth import (
    create_session_token,
    extract_bearer_token,
    get_client_ip,
    get_local_pairing_passcode,
    is_local_request,
    is_remote_auth_required,
    require_access,
    set_lan_passcode,
    verify_lan_passcode,
    verify_session_token,
)
from app.core.database import get_db
from app.network.monitor import get_primary_local_ip
from app.schemas.schemas import LoginRequest, PasscodeUpdateRequest

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.get("/status")
def auth_status(request: Request, db: Session = Depends(get_db)) -> dict:
    local = is_local_request(request)
    token = extract_bearer_token(request)
    authenticated = local or not is_remote_auth_required(db) or verify_session_token(db, token)
    return {
        "authenticated": authenticated,
        "is_local_client": local,
        "remote_auth_required": is_remote_auth_required(db),
        "client_ip": get_client_ip(request),
        "local_ip": get_primary_local_ip(),
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    if not verify_lan_passcode(db, payload.passcode):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid LAN pairing passcode.",
        )
    token, expires_at = create_session_token(db, client_label=payload.client_label)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at,
        "client_ip": get_client_ip(request),
    }


@router.get("/pairing-info")
def pairing_info(request: Request, db: Session = Depends(get_db)) -> dict:
    """Expose pairing passcode EXCLUSIVELY to local loopback operator."""
    if not is_local_request(request):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Pairing passcode can only be viewed directly from the host laptop.",
        )
    return {
        "local_ip": get_primary_local_ip(),
        "passcode": get_local_pairing_passcode(db),
        "remote_auth_required": is_remote_auth_required(db),
    }


@router.post("/rotate-passcode")
def rotate_passcode(
    request: Request,
    payload: PasscodeUpdateRequest | None = None,
    db: Session = Depends(get_db),
) -> dict:
    if not is_local_request(request):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Passcode rotation is restricted to the local laptop.",
        )
    new_code = payload.new_passcode if payload else f"{secrets.randbelow(900000) + 100000}"
    try:
        stored = set_lan_passcode(db, new_code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"passcode": stored, "message": "LAN pairing passcode updated."}


@router.get("/verify")
def verify(request: Request, db: Session = Depends(get_db)) -> dict:
    require_access(request, db)
    return {"ok": True}
