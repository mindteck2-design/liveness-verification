from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.adapters.db import get_db
from backend.app.api.deps import get_session_service
from backend.app.core.errors import AppError
from backend.app.core.security import (
    AuthenticatedUser,
    ensure_case_access,
    get_current_user,
    require_admin,
)
from backend.app.domain.kyc_service import KycService
from backend.app.domain.session_service import SessionService
from backend.app.schemas.kyc import (
    KycCaseCreate,
    KycCaseCreatedResponse,
    KycCaseResponse,
    KycReviewRequest,
)

router = APIRouter(
    prefix="/v1/kyc",
    tags=["kyc"],
)

service = KycService()


@router.post("/cases", response_model=KycCaseCreatedResponse, status_code=201)
def create_case(
    body: KycCaseCreate,
    db: Session = Depends(get_db),
    session_service: SessionService = Depends(get_session_service),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    case, session = service.create_case(db, body, session_service, actor=user.username)
    return {
        "case": service.to_public(case),
        "session": session_service.to_public(session),
    }


@router.get("/cases", response_model=list[KycCaseResponse])
def list_cases(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict]:
    owner = user.username if user.role != "admin" else None
    return [
        service.to_public(row)
        for row in service.list_cases(db, limit, offset, owner_username=owner)
    ]


@router.get("/cases/{case_id}", response_model=KycCaseResponse)
def get_case(
    case_id: str,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    ensure_case_access(db, user, case_id)
    return service.to_public(service.get_case(db, case_id))


@router.post("/cases/{case_id}/restart", response_model=KycCaseCreatedResponse)
def restart_liveness(
    case_id: str,
    db: Session = Depends(get_db),
    session_service: SessionService = Depends(get_session_service),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    ensure_case_access(db, user, case_id)
    if (
        user.role != "admin"
        and service.get_case(db, case_id).review_status == "manual_review"
    ):
        raise AppError(
            "An admin must restart liveness after manual review",
            status_code=403,
            code="admin_restart_required",
        )
    case, session = service.restart_liveness(
        db, case_id, session_service, actor=user.username
    )
    return {
        "case": service.to_public(case),
        "session": session_service.to_public(session),
    }


@router.post("/cases/{case_id}/review", response_model=KycCaseResponse)
def review_case(
    case_id: str,
    body: KycReviewRequest,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_admin),
) -> dict:
    authorized_body = body.model_copy(update={"operator": user.username})
    row = service.apply_review(db, case_id, authorized_body)
    return service.to_public(row)


@router.get("/dashboard")
def get_dashboard(
    db: Session = Depends(get_db),
    _: AuthenticatedUser = Depends(require_admin),
) -> dict:
    dashboard = service.dashboard(db)
    dashboard["recent_cases"] = [
        service.to_public(row) for row in service.list_cases(db, limit=8)
    ]
    return dashboard
