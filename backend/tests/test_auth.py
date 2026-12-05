from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.adapters.db import get_db
from backend.app.api.deps import get_session_service
from backend.app.api.routes import auth, kyc, results, sessions
from backend.app.api.routes.auth import login_info, register
from backend.app.core.config import get_settings
from backend.app.core.security import (
    AuthenticatedUser,
    ensure_case_access,
    ensure_session_access,
    get_current_user,
    revoke_auth_session,
    verify_credentials,
    verify_password,
)
from backend.app.domain.models import Base, KycCase, KycCaseEvent, KycUser, LivenessSession
from backend.app.schemas.auth import RegisterRequest


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_register_login_and_logout_user_session(db: Session, monkeypatch):
    settings = SimpleNamespace(admin_username="root-admin", admin_password="admin-secret")
    monkeypatch.setattr("backend.app.api.routes.auth.get_settings", lambda: settings)
    monkeypatch.setattr("backend.app.core.security.get_settings", lambda: settings)

    response = register(
        RegisterRequest(
            username="Example.User",
            password="long-user-password-123",
            password_confirmation="long-user-password-123",
        ),
        db,
    )
    db.flush()

    stored_user = db.query(KycUser).one()
    assert stored_user.username == "example.user"
    assert stored_user.password_hash != "long-user-password-123"
    assert verify_password("long-user-password-123", stored_user.password_hash)
    assert response["user"] == {"username": "example.user", "role": "user"}

    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=response["access_token"],
    )
    current_user = get_current_user(credentials, db)
    assert current_user.username == "example.user"
    assert verify_credentials(db, "example.user", "incorrect-password") is None

    revoke_auth_session(db, current_user.token_hash)
    with pytest.raises(HTTPException) as error:
        get_current_user(credentials, db)
    assert error.value.status_code == 401


def test_admin_credentials_are_server_configured(db: Session, monkeypatch):
    settings = SimpleNamespace(admin_username="root-admin", admin_password="admin-secret")
    monkeypatch.setattr("backend.app.core.security.get_settings", lambda: settings)

    admin = verify_credentials(db, "root-admin", "admin-secret")
    assert admin is not None
    assert admin.role == "admin"
    assert verify_credentials(db, "root-admin", "wrong") is None


def test_user_access_is_limited_to_owned_case_and_session(db: Session):
    session = LivenessSession(
        status="aligning",
        challenge_order="[]",
        passed_challenges="[]",
        motion_state="{}",
        instruction="Position your face",
        verdict="pending",
    )
    db.add(session)
    db.flush()
    case = KycCase(
        customer_id="C-1",
        customer_name="Example",
        date_of_birth=date(1950, 1, 1),
        mobile_number="0000000000",
        kyc_reference="REF-1",
        consented_at=datetime.now(timezone.utc),
        liveness_session_id=session.id,
    )
    db.add(case)
    db.flush()
    db.add(KycCaseEvent(case_id=case.id, event_type="kyc_registered", actor="owner"))
    db.flush()

    owner = AuthenticatedUser(username="owner", role="user", token_hash="")
    other_user = AuthenticatedUser(username="other", role="user", token_hash="")
    admin = AuthenticatedUser(username="root-admin", role="admin", token_hash="")

    ensure_case_access(db, owner, case.id)
    ensure_session_access(db, owner, session.id)
    ensure_case_access(db, admin, case.id)
    ensure_session_access(db, admin, session.id)
    with pytest.raises(HTTPException) as case_error:
        ensure_case_access(db, other_user, case.id)
    assert case_error.value.status_code == 404
    with pytest.raises(HTTPException) as session_error:
        ensure_session_access(db, other_user, session.id)
    assert session_error.value.status_code == 404


def test_environment_settings_override_yaml(monkeypatch):
    monkeypatch.setenv("VERIFLY_DATABASE_URL", "sqlite:///./e2e-auth-test.db")
    monkeypatch.setenv("VERIFLY_ADMIN_USERNAME", "env-admin")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.database_url == "sqlite:///./e2e-auth-test.db"
        assert settings.admin_username == "env-admin"
    finally:
        get_settings.cache_clear()


def test_development_admin_defaults_and_login_info_are_development_only(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("VERIFLY_ADMIN_USERNAME", "")
    monkeypatch.setenv("VERIFLY_ADMIN_PASSWORD", "")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.admin_username == "admin"
        assert settings.admin_password == "VeriflyDev!2026"
        monkeypatch.setattr("backend.app.api.routes.auth.get_settings", lambda: settings)
        assert login_info() == {
            "admin_username": "admin",
            "admin_password": "VeriflyDev!2026",
        }

        production_settings = SimpleNamespace(
            app_env="production",
            admin_username="production-admin",
            admin_password="production-secret",
        )
        monkeypatch.setattr(
            "backend.app.api.routes.auth.get_settings",
            lambda: production_settings,
        )
        assert login_info() == {"admin_username": "production-admin"}
    finally:
        get_settings.cache_clear()


def test_role_flows_and_dashboard_counts_match_cases(db: Session, monkeypatch):
    settings = SimpleNamespace(admin_username="root-admin", admin_password="admin-secret")
    monkeypatch.setattr("backend.app.api.routes.auth.get_settings", lambda: settings)
    monkeypatch.setattr("backend.app.core.security.get_settings", lambda: settings)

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

        def to_public(self, row):
            return {
                "session_id": row.id,
                "status": row.status,
                "verdict": row.verdict,
                "instruction": row.instruction,
                "seconds_left": row.seconds_left,
                "active_index": row.active_index,
                "challenges": [],
                "passed_challenges": [],
                "spoof_score": row.spoof_score,
                "quality_ok": row.quality_ok,
                "face_present": row.face_present,
                "portrait_path": row.portrait_path,
            }

    app = FastAPI()
    app.include_router(auth.router)
    app.include_router(kyc.router)
    app.include_router(sessions.router)
    app.include_router(results.router)

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_session_service] = SessionCreator
    client = TestClient(app)

    assert client.get("/v1/kyc/dashboard").status_code == 401

    user_a = client.post(
        "/v1/auth/register",
        json={
            "username": "user-a",
            "password": "user-a-password-123",
            "password_confirmation": "user-a-password-123",
        },
    )
    user_b = client.post(
        "/v1/auth/register",
        json={
            "username": "user-b",
            "password": "user-b-password-123",
            "password_confirmation": "user-b-password-123",
        },
    )
    assert user_a.status_code == user_b.status_code == 201
    user_a_token = user_a.json()["access_token"]
    user_b_token = user_b.json()["access_token"]

    def create_case(token: str, suffix: str):
        return client.post(
            "/v1/kyc/cases",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "customer_id": f"C-{suffix}",
                "customer_name": f"Customer {suffix}",
                "date_of_birth": "1950-01-01",
                "mobile_number": "9000000000",
                "kyc_reference": f"REF-{suffix}",
                "consent": True,
            },
        )

    case_a = create_case(user_a_token, "A")
    case_b = create_case(user_b_token, "B")
    assert case_a.status_code == case_b.status_code == 201
    case_a_payload = case_a.json()["case"]
    session_a_id = case_a_payload["liveness_session_id"]

    user_a_headers = {"Authorization": f"Bearer {user_a_token}"}
    user_b_headers = {"Authorization": f"Bearer {user_b_token}"}
    assert len(client.get("/v1/kyc/cases", headers=user_a_headers).json()) == 1
    assert len(client.get("/v1/kyc/cases", headers=user_b_headers).json()) == 1
    assert (
        client.get(
            f"/v1/kyc/cases/{case_a_payload['case_id']}", headers=user_b_headers
        ).status_code
        == 404
    )
    assert client.get("/v1/kyc/dashboard", headers=user_a_headers).status_code == 403
    assert (
        client.post(
            f"/v1/kyc/cases/{case_a_payload['case_id']}/review",
            headers=user_a_headers,
            json={
                "status": "manual_review",
                "reason": "Identity needs additional review",
            },
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/v1/sessions/{session_a_id}/result", headers=user_b_headers
        ).status_code
        == 404
    )

    admin_login = client.post(
        "/v1/auth/login",
        json={"username": "root-admin", "password": "admin-secret"},
    )
    assert admin_login.status_code == 200
    admin_headers = {
        "Authorization": f"Bearer {admin_login.json()['access_token']}"
    }
    assert len(client.get("/v1/kyc/cases", headers=admin_headers).json()) == 2
    reviewed = client.post(
        f"/v1/kyc/cases/{case_a_payload['case_id']}/review",
        headers=admin_headers,
        json={
            "status": "manual_review",
            "reason": "Identity needs additional review",
            "notes": "Check the submitted identity record",
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["reviewed_by"] == "root-admin"

    dashboard = client.get("/v1/kyc/dashboard", headers=admin_headers).json()
    assert dashboard["total"] == 2
    assert sum(item["count"] for item in dashboard["distribution"]) == 2
    assert dashboard["manual_review"] == 1
    assert dashboard["pending"] == 1

    assert client.post("/v1/auth/logout", headers=user_a_headers).status_code == 204
    assert client.get("/v1/auth/me", headers=user_a_headers).status_code == 401
    app.dependency_overrides.clear()
