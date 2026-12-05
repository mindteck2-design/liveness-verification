from datetime import date, datetime, timezone

from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.domain.kyc_seed import DEMO_CASE_COUNT, seed_demo_kyc_cases
from backend.app.domain.kyc_service import KycService
from backend.app.domain.models import Base, KycCase, LivenessSession


def create_test_db() -> tuple[Engine, Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, Session(engine)


def test_seed_adds_one_hundred_synthetic_cases_once():
    engine, db = create_test_db()
    try:
        assert seed_demo_kyc_cases(db) == DEMO_CASE_COUNT
        db.commit()
        assert db.scalar(select(func.count(KycCase.id))) == DEMO_CASE_COUNT
        assert db.scalar(
            select(func.count(KycCase.id)).where(
                KycCase.customer_id.like("DEMO-CUST-%")
            )
        ) == DEMO_CASE_COUNT
        assert KycService().dashboard(db)["total"] == DEMO_CASE_COUNT
        assert KycService().dashboard(db)["demo_records"] == DEMO_CASE_COUNT

        assert seed_demo_kyc_cases(db) == 0
        db.commit()
        assert db.scalar(select(func.count(KycCase.id))) == DEMO_CASE_COUNT
    finally:
        db.close()
        engine.dispose()


def test_seed_does_not_mix_demo_data_into_existing_case_database():
    engine, db = create_test_db()
    try:
        session = LivenessSession(
            status="aligning",
            challenge_order="[]",
            passed_challenges="[]",
            motion_state="{}",
            instruction="",
            verdict="pending",
        )
        db.add(session)
        db.flush()
        db.add(
            KycCase(
                customer_id="CUSTOMER-REAL",
                customer_name="Existing Customer",
                date_of_birth=date(1950, 1, 1),
                mobile_number="0000000000",
                kyc_reference="EXISTING-CASE",
                consented_at=datetime.now(timezone.utc),
                liveness_session_id=session.id,
            )
        )
        db.commit()

        assert seed_demo_kyc_cases(db) == 0
        assert db.scalar(select(func.count(KycCase.id))) == 1
    finally:
        db.close()
        engine.dispose()
