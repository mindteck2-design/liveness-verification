from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.adapters.db import get_db
from backend.app.api.deps import get_session_service
from backend.app.core.security import (
    AuthenticatedUser,
    ensure_session_access,
    get_current_user,
    require_admin,
)
from backend.app.domain.session_service import SessionService
from backend.app.schemas.session import CaptureRequest, SessionResponse

router = APIRouter(
    prefix="/v1/sessions",
    tags=["sessions"],
)


@router.post("", response_model=SessionResponse)
def create_session(
    db: Session = Depends(get_db),
    service: SessionService = Depends(get_session_service),
    _: AuthenticatedUser = Depends(require_admin),
) -> dict:
    row = service.create_session(db)
    return service.to_public(row)


@router.get("/{session_id}", response_model=SessionResponse)
def get_session(
    session_id: str,
    db: Session = Depends(get_db),
    service: SessionService = Depends(get_session_service),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    ensure_session_access(db, user, session_id)
    row = service.get_session(db, session_id)
    return service.to_public(row)


@router.post("/{session_id}/retry", response_model=SessionResponse)
def retry_challenge(
    session_id: str,
    db: Session = Depends(get_db),
    service: SessionService = Depends(get_session_service),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    ensure_session_access(db, user, session_id)
    row = service.retry_challenge(db, session_id)
    return service.to_public(row)


@router.post("/{session_id}/capture", response_model=SessionResponse)
def capture(
    session_id: str,
    body: CaptureRequest,
    db: Session = Depends(get_db),
    service: SessionService = Depends(get_session_service),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    ensure_session_access(db, user, session_id)
    row = service.capture(db, session_id, body.image_base64)
    return service.to_public(row)


@router.post("/{session_id}/confirm", response_model=SessionResponse)
def confirm(
    session_id: str,
    db: Session = Depends(get_db),
    service: SessionService = Depends(get_session_service),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    ensure_session_access(db, user, session_id)
    row = service.confirm(db, session_id)
    return service.to_public(row)
