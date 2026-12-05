from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, joinedload

from backend.app.core.errors import AppError
from backend.app.domain.models import (
    KycCase,
    KycCaseEvent,
    LivenessSession,
    SessionStatus,
)
from backend.app.domain.session_service import SessionService
from backend.app.schemas.kyc import KycCaseCreate, KycReviewRequest

FINAL_REVIEW_STATUSES = {"approved", "rejected"}
LIVENESS_COMPLETE_STATUSES = {
    SessionStatus.VERIFIED.value,
    SessionStatus.CAPTURED.value,
    SessionStatus.CONFIRMED.value,
}
NON_ACTIVE_LIVENESS_STATUSES = LIVENESS_COMPLETE_STATUSES | {
    SessionStatus.CHALLENGE_FAILED.value,
    SessionStatus.EXPIRED.value,
}


class KycService:
    def create_case(
        self,
        db: Session,
        request: KycCaseCreate,
        sessions: SessionService,
        actor: str = "",
    ) -> tuple[KycCase, LivenessSession]:
        session_row = sessions.create_session(db)
        row = KycCase(
            customer_id=request.customer_id.strip(),
            customer_name=request.customer_name.strip(),
            date_of_birth=request.date_of_birth,
            mobile_number=request.mobile_number.strip(),
            kyc_reference=request.kyc_reference.strip(),
            consented_at=datetime.now(timezone.utc),
            assistance_mode="assisted" if request.assisted else "self",
            assisted_by=request.assisted_by.strip() if request.assisted else "",
            liveness_session_id=session_row.id,
            liveness_session=session_row,
            review_status="open",
        )
        db.add(row)
        db.flush()
        db.add(
            KycCaseEvent(
                case_id=row.id,
                event_type="kyc_registered",
                actor=actor or row.assisted_by,
                detail=json.dumps({"liveness_session_id": session_row.id}),
            )
        )
        return row, session_row

    def get_case(self, db: Session, case_id: str) -> KycCase:
        row = db.scalar(
            select(KycCase)
            .options(joinedload(KycCase.liveness_session))
            .where(KycCase.id == case_id)
        )
        if row is None:
            raise AppError("KYC case not found", status_code=404, code="kyc_case_not_found")
        return row

    def restart_liveness(
        self,
        db: Session,
        case_id: str,
        sessions: SessionService,
        actor: str = "",
    ) -> tuple[KycCase, LivenessSession]:
        row = self.get_case(db, case_id)
        if row.review_status in FINAL_REVIEW_STATUSES:
            raise AppError(
                "A finalized KYC case cannot restart liveness",
                code="review_already_final",
            )
        previous_session_id = row.liveness_session_id
        reviewer = row.reviewed_by
        session_row = sessions.create_session(db)
        row.liveness_session = session_row
        row.liveness_session_id = session_row.id
        row.review_status = "open"
        row.review_reason = ""
        row.review_notes = ""
        row.reviewed_by = ""
        db.add(
            KycCaseEvent(
                case_id=row.id,
                event_type="liveness_restarted",
                actor=actor or reviewer,
                detail=json.dumps(
                    {
                        "previous_session_id": previous_session_id,
                        "new_session_id": session_row.id,
                    }
                ),
            )
        )
        db.add(row)
        return row, session_row

    def list_cases(
        self,
        db: Session,
        limit: int = 50,
        offset: int = 0,
        owner_username: str | None = None,
    ) -> list[KycCase]:
        statement = select(KycCase).options(joinedload(KycCase.liveness_session))
        if owner_username is not None:
            owner_cases = select(KycCaseEvent.case_id).where(
                KycCaseEvent.event_type == "kyc_registered",
                KycCaseEvent.actor == owner_username,
            )
            statement = statement.where(KycCase.id.in_(owner_cases))
        return list(
            db.scalars(
                statement.order_by(KycCase.created_at.desc())
                .offset(offset)
                .limit(limit)
            ).unique()
        )

    def apply_review(
        self,
        db: Session,
        case_id: str,
        request: KycReviewRequest,
    ) -> KycCase:
        row = self.get_case(db, case_id)
        if row.review_status in FINAL_REVIEW_STATUSES:
            raise AppError(
                "A finalized KYC case cannot be reviewed again",
                code="review_already_final",
            )
        if request.status == "approved" and row.liveness_session.status not in LIVENESS_COMPLETE_STATUSES:
            raise AppError(
                "KYC approval requires completed liveness verification",
                code="liveness_not_verified",
            )
        if request.status == "approved" and not request.notes.strip():
            raise AppError(
                "Approval requires notes confirming the independent identity review",
                code="approval_notes_required",
            )
        if (
            request.status in {"manual_review", "rejected"}
            and row.liveness_session.status
            not in NON_ACTIVE_LIVENESS_STATUSES
        ):
            row.liveness_session.status = SessionStatus.EXPIRED.value
            row.liveness_session.instruction = "Liveness paused for KYC review"
            row.liveness_session.seconds_left = 0
            row.liveness_session.deadline_ms = None
        row.review_status = request.status
        row.review_reason = request.reason.strip()
        row.review_notes = request.notes.strip()
        row.reviewed_by = request.operator.strip()
        db.add(
            KycCaseEvent(
                case_id=row.id,
                event_type=f"review_{request.status}",
                actor=row.reviewed_by,
                detail=json.dumps(
                    {"reason": row.review_reason, "notes": row.review_notes}
                ),
            )
        )
        db.add(row)
        return row

    def to_public(self, row: KycCase) -> dict[str, Any]:
        session_status = row.liveness_session.status
        if row.review_status in {"manual_review", "approved", "rejected"}:
            status = row.review_status
        elif session_status in LIVENESS_COMPLETE_STATUSES:
            status = "liveness_verified"
        elif session_status == SessionStatus.CHALLENGE_FAILED.value:
            status = "failed"
        else:
            status = "pending"
        return {
            "case_id": row.id,
            "customer_id": row.customer_id,
            "customer_name": row.customer_name,
            "is_demo": row.customer_id.startswith("DEMO-CUST-"),
            "date_of_birth": row.date_of_birth,
            "mobile_number": row.mobile_number,
            "kyc_reference": row.kyc_reference,
            "assistance_mode": row.assistance_mode,
            "assisted_by": row.assisted_by,
            "status": status,
            "review_reason": row.review_reason,
            "review_notes": row.review_notes,
            "reviewed_by": row.reviewed_by,
            "liveness_session_id": row.liveness_session_id,
            "liveness_status": session_status,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }

    def dashboard(self, db: Session) -> dict[str, Any]:
        status_expr = case(
            (KycCase.review_status.in_(("manual_review", "approved", "rejected")), KycCase.review_status),
            (LivenessSession.status.in_(tuple(LIVENESS_COMPLETE_STATUSES)), "liveness_verified"),
            (LivenessSession.status == SessionStatus.CHALLENGE_FAILED.value, "failed"),
            else_="pending",
        )
        count_rows = db.execute(
            select(status_expr, func.count(KycCase.id))
            .join(LivenessSession, KycCase.liveness_session_id == LivenessSession.id)
            .group_by(status_expr)
        ).all()
        counts = {status: count for status, count in count_rows}

        dialect = db.get_bind().dialect.name
        month_expr = (
            func.to_char(KycCase.created_at, "YYYY-MM")
            if dialect == "postgresql"
            else func.strftime("%Y-%m", KycCase.created_at)
        )
        month_rows = db.execute(
            select(month_expr, status_expr, func.count(KycCase.id))
            .join(LivenessSession, KycCase.liveness_session_id == LivenessSession.id)
            .group_by(month_expr, status_expr)
            .order_by(month_expr)
        ).all()
        monthly: dict[str, dict[str, int]] = {}
        for month, status, count in month_rows:
            if month:
                monthly.setdefault(month, {})[status] = count
        total = sum(counts.values())
        verified = counts.get("approved", 0)
        demo_records = db.scalar(
            select(func.count(KycCase.id)).where(
                KycCase.customer_id.like("DEMO-CUST-%")
            )
        ) or 0
        return {
            "total": total,
            "demo_records": demo_records,
            "verified": verified,
            "success_rate": round((verified / total) * 100, 1) if total else 0,
            "pending": counts.get("pending", 0) + counts.get("liveness_verified", 0),
            "liveness_verified": counts.get("liveness_verified", 0),
            "failed": counts.get("failed", 0) + counts.get("rejected", 0),
            "manual_review": counts.get("manual_review", 0),
            "distribution": [
                {"status": status, "count": counts.get(status, 0)}
                for status in ("approved", "liveness_verified", "pending", "manual_review", "failed", "rejected")
            ],
            "monthly": [
                {"month": month, **values}
                for month, values in sorted(monthly.items())[-12:]
            ],
        }
