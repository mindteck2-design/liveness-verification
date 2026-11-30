from __future__ import annotations

from sqlalchemy.orm import Session

from backend.app.domain.models import ChallengeEvent, FrameEvent


class AuditService:
    def log_challenge(
        self,
        db: Session,
        session_id: str,
        event_type: str,
        challenge: str | None = None,
        detail: str = "",
    ) -> None:
        db.add(
            ChallengeEvent(
                session_id=session_id,
                event_type=event_type,
                challenge=challenge,
                detail=detail,
            )
        )

    def log_frame(
        self,
        db: Session,
        session_id: str,
        *,
        face_count: int,
        quality_ok: bool,
        spoof_score: float,
        luminance: float,
        blur_var: float,
    ) -> None:
        db.add(
            FrameEvent(
                session_id=session_id,
                face_count=face_count,
                quality_ok=quality_ok,
                spoof_score=spoof_score,
                luminance=luminance,
                blur_var=blur_var,
            )
        )
