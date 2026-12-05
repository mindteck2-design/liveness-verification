from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from pydantic import ValidationError

from backend.app.core.errors import AppError
from backend.app.domain.kyc_service import KycService
from backend.app.domain.models import Base, KycCase, KycCaseEvent, LivenessSession
from backend.app.schemas.kyc import KycCaseCreate, KycReviewRequest


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def add_case(db: Session, liveness_status: str = "confirmed") -> KycCase:
    session = LivenessSession(
        status=liveness_status,
        challenge_order="[]",
        passed_challenges="[]",
        motion_state="{}",
        instruction="",
        verdict="pending",
    )
    db.add(session)
    db.flush()
    case = KycCase(
        customer_id="C-100",
        customer_name="Example Customer",
        date_of_birth=date(1950, 1, 1),
        mobile_number="9000000000",
        kyc_reference="KYC-100",
        consented_at=datetime.now(timezone.utc),
        liveness_session_id=session.id,
        liveness_session=session,
        review_status="open",
    )
    db.add(case)
    db.flush()
    return case


class SessionCreator:
    def create_session(self, database):
        row = LivenessSession(
            status="aligning",
            challenge_order="[]",
            passed_challenges="[]",
            motion_state="{}",
            instruction="Position your face",
            verdict="pending",
        )
        database.add(row)
        database.flush()
        return row


def test_registration_links_case_to_liveness_session(db: Session):
    request = KycCaseCreate(
        customer_id="C-200",
        customer_name="Kyc Customer",
        date_of_birth=date(1948, 3, 10),
        mobile_number="9000000001",
        kyc_reference="REF-200",
        consent=True,
    )
    case, session = KycService().create_case(db, request, SessionCreator())

    assert case.liveness_session_id == session.id
    assert KycService().to_public(case)["status"] == "pending"


def test_completed_liveness_is_not_final_kyc_approval(db: Session):
    case = add_case(db)
    service = KycService()

    assert service.to_public(case)["status"] == "liveness_verified"
    dashboard = service.dashboard(db)
    assert dashboard["verified"] == 0
    assert dashboard["pending"] == 1
    assert dashboard["liveness_verified"] == 1


def test_approval_requires_completed_liveness_and_review_notes(db: Session):
    service = KycService()
    incomplete = add_case(db, liveness_status="challenge_active")
    approval = KycReviewRequest(
        status="approved",
        reason="Identity documents reviewed",
        notes="Matched approved identity record.",
        operator="operator-1",
    )

    with pytest.raises(AppError, match="requires completed liveness"):
        service.apply_review(db, incomplete.id, approval)

    complete = add_case(db)
    approval_without_notes = KycReviewRequest(
        status="approved",
        reason="Identity documents reviewed",
        notes="",
        operator="operator-1",
    )
    with pytest.raises(AppError, match="requires notes"):
        service.apply_review(db, complete.id, approval_without_notes)

    result = service.apply_review(db, complete.id, approval)
    assert service.to_public(result)["status"] == "approved"


def test_assisted_registration_requires_operator_identity():
    with pytest.raises(ValidationError, match="Assistant name is required"):
        KycCaseCreate(
            customer_id="C-300",
            customer_name="Assisted Customer",
            date_of_birth=date(1946, 8, 2),
            mobile_number="9000000002",
            kyc_reference="REF-300",
            consent=True,
            assisted=True,
        )


def test_manual_review_pauses_active_liveness(db: Session):
    case = add_case(db, liveness_status="challenge_active")
    request = KycReviewRequest(
        status="manual_review",
        reason="Customer needs assisted verification",
        operator="operator-2",
    )

    reviewed = KycService().apply_review(db, case.id, request)

    assert reviewed.liveness_session.status == "expired"
    assert KycService().to_public(reviewed)["status"] == "manual_review"


def test_manual_review_case_can_restart_liveness(db: Session):
    service = KycService()
    case = add_case(db, liveness_status="challenge_active")
    manual_review = KycReviewRequest(
        status="manual_review",
        reason="Needs more time",
        operator="operator-3",
    )
    service.apply_review(db, case.id, manual_review)

    restarted, session = service.restart_liveness(db, case.id, SessionCreator())

    assert restarted.liveness_session_id == session.id
    assert restarted.liveness_session.status == "aligning"
    assert restarted.review_status == "open"
    assert service.to_public(restarted)["status"] == "pending"
    restart_event = db.query(KycCaseEvent).filter_by(
        case_id=case.id,
        event_type="liveness_restarted",
    ).one()
    assert restart_event.actor == "operator-3"
