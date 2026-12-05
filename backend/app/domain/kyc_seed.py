from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.domain.models import KycCase, KycCaseEvent, LivenessSession

DEMO_CASE_COUNT = 100
DEMO_CHALLENGES = ["blink", "nod"]


def seed_demo_kyc_cases(db: Session) -> int:
    if db.scalar(select(KycCase.id).limit(1)) is not None:
        return 0

    now = datetime.now(timezone.utc)
    now_ms = int(now.timestamp() * 1000)
    sessions = []
    cases = []
    events = []

    for number in range(1, DEMO_CASE_COUNT + 1):
        created_at = now - timedelta(days=(number * 3) % 365)
        if number <= 55:
            session_status = "confirmed"
            review_status = "approved"
            passed_challenges = DEMO_CHALLENGES
        elif number <= 70:
            session_status = "confirmed"
            review_status = "open"
            passed_challenges = DEMO_CHALLENGES
        elif number <= 88:
            session_status = "challenge_active" if number % 2 else "aligning"
            review_status = "open"
            passed_challenges = []
        elif number <= 95:
            session_status = "expired"
            review_status = "manual_review"
            passed_challenges = ["blink"]
        else:
            session_status = "challenge_failed"
            review_status = "open"
            passed_challenges = ["blink"]

        session_id = str(uuid.uuid4())
        session = LivenessSession(
            id=session_id,
            status=session_status,
            challenge_order=json.dumps(DEMO_CHALLENGES),
            active_index=1 if passed_challenges else 0,
            passed_challenges=json.dumps(passed_challenges),
            deadline_ms=now_ms + 12_000 if session_status == "challenge_active" else None,
            spoof_score=0.82 if session_status == "confirmed" else 0.0,
            quality_ok=session_status == "confirmed",
            face_present=session_status in {"confirmed", "challenge_active"},
            instruction=(
                "Synthetic demonstration record"
                if session_status in {"confirmed", "expired", "challenge_failed"}
                else "Position your face in the frame"
            ),
            seconds_left=12 if session_status == "challenge_active" else 0,
            verdict=(
                "passed" if session_status == "confirmed"
                else "failed" if session_status == "challenge_failed"
                else "pending"
            ),
            motion_state="{}",
            created_at=created_at,
            updated_at=created_at,
        )
        is_assisted = number % 10 == 0
        case_id = str(uuid.uuid4())
        review_reason = (
            "Synthetic demo outcome"
            if review_status == "approved"
            else "Assisted review demonstration"
            if review_status == "manual_review"
            else ""
        )
        reviewed_by = (
            "DEMO-OPERATOR"
            if review_status in {"approved", "manual_review"}
            else ""
        )
        cases.append(
            KycCase(
                id=case_id,
                customer_id=f"DEMO-CUST-{number:04d}",
                customer_name=f"Demo Senior Citizen {number:03d}",
                date_of_birth=date(1940 + (number % 26), 1 + (number % 12), 1 + (number % 27)),
                mobile_number=f"000000{number:04d}",
                kyc_reference=f"DEMO-KYC-{number:04d}",
                consented_at=created_at,
                assistance_mode="assisted" if is_assisted else "self",
                assisted_by="DEMO-OPERATOR" if is_assisted else "",
                liveness_session_id=session_id,
                review_status=review_status,
                review_reason=review_reason,
                review_notes=(
                    "Synthetic sample only; no real identity verification was performed."
                    if review_status in {"approved", "manual_review"}
                    else ""
                ),
                reviewed_by=reviewed_by,
                created_at=created_at,
                updated_at=created_at,
            )
        )
        sessions.append(session)
        events.append(
            KycCaseEvent(
                case_id=case_id,
                event_type="demo_seeded",
                actor="DEMO-SEED",
                detail="Synthetic demonstration record; not a real customer or KYC decision.",
                created_at=created_at,
            )
        )

    db.add_all(sessions)
    db.add_all(cases)
    db.add_all(events)
    db.flush()
    return DEMO_CASE_COUNT
