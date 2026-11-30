from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.adapters.db import get_db
from backend.app.api.deps import get_session_service
from backend.app.core.security import require_api_key
from backend.app.domain.session_service import SessionService
from backend.app.schemas.session import ResultResponse

router = APIRouter(
    prefix="/v1/sessions",
    tags=["results"],
    dependencies=[Depends(require_api_key)],
)


@router.get("/{session_id}/result", response_model=ResultResponse)
def get_result(
    session_id: str,
    db: Session = Depends(get_db),
    service: SessionService = Depends(get_session_service),
) -> dict:
    row = service.get_session(db, session_id)
    return {
        "session_id": row.id,
        "status": row.status,
        "verdict": row.verdict,
        "passed_challenges": json.loads(row.passed_challenges),
        "spoof_score": row.spoof_score,
        "instruction": row.instruction,
        "portrait_path": row.portrait_path,
    }
