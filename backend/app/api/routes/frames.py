from __future__ import annotations

import base64

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from backend.app.adapters.db import get_db
from backend.app.api.deps import get_session_service, settings_dep
from backend.app.core.config import Settings
from backend.app.core.errors import AppError
from backend.app.core.security import AuthenticatedUser, ensure_session_access, get_current_user
from backend.app.domain.session_service import SessionService
from backend.app.schemas.frame import FrameBase64Request
from backend.app.schemas.session import SessionResponse

router = APIRouter(
    prefix="/v1/sessions",
    tags=["frames"],
)


def _decode_image(data: bytes, settings: Settings) -> np.ndarray:
    if len(data) > settings.max_frame_bytes:
        raise AppError("Frame too large", code="frame_too_large")
    arr = np.frombuffer(data, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise AppError("Invalid image payload", code="invalid_image")
    return frame


@router.post("/{session_id}/frames", response_model=SessionResponse)
async def post_frame_multipart(
    session_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    service: SessionService = Depends(get_session_service),
    settings: Settings = Depends(settings_dep),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    ensure_session_access(db, user, session_id)
    data = await file.read()
    frame = _decode_image(data, settings)
    return service.process_frame(db, session_id, frame)


@router.post("/{session_id}/frames/json", response_model=SessionResponse)
def post_frame_json(
    session_id: str,
    body: FrameBase64Request,
    db: Session = Depends(get_db),
    service: SessionService = Depends(get_session_service),
    settings: Settings = Depends(settings_dep),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    ensure_session_access(db, user, session_id)
    raw = body.image_base64
    if "," in raw and raw.startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        data = base64.b64decode(raw, validate=False)
    except Exception as exc:  # noqa: BLE001
        raise AppError("Invalid base64 image", code="invalid_image") from exc
    frame = _decode_image(data, settings)
    try:
        return service.process_frame(db, session_id, frame)
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AppError(
            f"Frame processing failed: {exc}",
            status_code=500,
            code="frame_processing_failed",
        ) from exc
