from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.adapters.db import get_db
from backend.app.core.config import get_settings
from backend.app.domain.models import AuthSession, KycCase, KycCaseEvent, KycUser

bearer_scheme = HTTPBearer(auto_error=False)
AUTH_SESSION_TTL = timedelta(hours=8)
PASSWORD_HASH_ITERATIONS = 600_000


@dataclass(frozen=True)
class AuthenticatedUser:
    username: str
    role: str
    token_hash: str


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_HASH_ITERATIONS
    )
    salt_encoded = base64.urlsafe_b64encode(salt).decode("ascii")
    digest_encoded = base64.urlsafe_b64encode(digest).decode("ascii")
    return f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}${salt_encoded}${digest_encoded}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        (
            algorithm,
            iterations_text,
            salt_encoded,
            expected_encoded,
        ) = stored_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_text)
        salt = base64.urlsafe_b64decode(salt_encoded.encode("ascii"))
        expected = base64.urlsafe_b64decode(expected_encoded.encode("ascii"))
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return secrets.compare_digest(actual, expected)


def verify_credentials(
    db: Session, username: str, password: str
) -> AuthenticatedUser | None:
    normalized_username = username.strip().lower()
    user_record = db.scalar(
        select(KycUser).where(
            KycUser.username == normalized_username,
            KycUser.is_active.is_(True),
        )
    )
    if user_record is not None:
        if verify_password(password, user_record.password_hash):
            return AuthenticatedUser(
                username=user_record.username,
                role="user",
                token_hash="",
            )
        return None

    settings = get_settings()
    configured_username = settings.admin_username.strip()
    if (
        configured_username
        and settings.admin_password
        and secrets.compare_digest(normalized_username, configured_username.lower())
        and secrets.compare_digest(password, settings.admin_password)
    ):
        return AuthenticatedUser(
            username=configured_username,
            role="admin",
            token_hash="",
        )
    return None


def create_auth_session(db: Session, user: AuthenticatedUser) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + AUTH_SESSION_TTL
    db.add(
        AuthSession(
            token_hash=_token_hash(token),
            username=user.username,
            role=user.role,
            expires_at=expires_at,
        )
    )
    return token, expires_at


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required"
        )
    token_hash = _token_hash(credentials.credentials)
    session = db.get(AuthSession, token_hash)
    if session is None or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )
    return AuthenticatedUser(
        username=session.username,
        role=session.role,
        token_hash=token_hash,
    )


def revoke_auth_session(db: Session, token_hash: str) -> None:
    session = db.get(AuthSession, token_hash)
    if session is not None and session.revoked_at is None:
        session.revoked_at = datetime.now(timezone.utc)
        db.add(session)


def require_admin(
    user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required"
        )
    return user


def ensure_case_access(db: Session, user: AuthenticatedUser, case_id: str) -> None:
    if user.role == "admin":
        return
    owns_case = db.scalar(
        select(KycCaseEvent.id)
        .join(KycCase, KycCaseEvent.case_id == KycCase.id)
        .where(
            KycCase.id == case_id,
            KycCaseEvent.event_type == "kyc_registered",
            KycCaseEvent.actor == user.username,
        )
        .limit(1)
    )
    if owns_case is None:
        raise HTTPException(status_code=404, detail="KYC case not found")


def ensure_session_access(
    db: Session, user: AuthenticatedUser, session_id: str
) -> None:
    if user.role == "admin":
        return
    owns_session = db.scalar(
        select(KycCaseEvent.id)
        .join(KycCase, KycCaseEvent.case_id == KycCase.id)
        .where(
            KycCase.liveness_session_id == session_id,
            KycCaseEvent.event_type == "kyc_registered",
            KycCaseEvent.actor == user.username,
        )
        .limit(1)
    )
    if owns_session is None:
        raise HTTPException(status_code=404, detail="Liveness session not found")
