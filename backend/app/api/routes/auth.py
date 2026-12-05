from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.adapters.db import get_db
from backend.app.core.config import get_settings
from backend.app.core.errors import AppError
from backend.app.core.security import (
    AuthenticatedUser,
    create_auth_session,
    get_current_user,
    hash_password,
    revoke_auth_session,
    verify_credentials,
)
from backend.app.domain.models import KycUser
from backend.app.schemas.auth import (
    AuthUserResponse,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.get("/login-info")
def login_info() -> dict:
    settings = get_settings()
    login_info = {"admin_username": settings.admin_username}
    if settings.app_env.lower() == "development":
        login_info["admin_password"] = settings.admin_password
    return login_info


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    if not (
        settings.admin_username.strip()
        and settings.admin_password
    ) and db.scalar(select(KycUser.id).limit(1)) is None:
        raise AppError(
            "No accounts are configured. Create a user account or configure admin credentials.",
            status_code=503,
            code="authentication_not_configured",
        )
    user = verify_credentials(db, body.username, body.password)
    if user is None:
        raise AppError(
            "Invalid username or password",
            status_code=401,
            code="invalid_credentials",
        )
    token, expires_at = create_auth_session(db, user)
    return {
        "access_token": token,
        "expires_at": expires_at,
        "user": {"username": user.username, "role": user.role},
    }


@router.post("/register", response_model=LoginResponse, status_code=201)
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> dict:
    username = body.username.strip().lower()
    settings = get_settings()
    if username == settings.admin_username.strip().lower():
        raise AppError("This username is reserved", status_code=409, code="username_reserved")
    if db.scalar(select(KycUser.id).where(KycUser.username == username)) is not None:
        raise AppError("Username is already registered", status_code=409, code="username_exists")
    user_record = KycUser(username=username, password_hash=hash_password(body.password))
    db.add(user_record)
    try:
        db.flush()
    except IntegrityError as exc:
        raise AppError(
            "Username is already registered",
            status_code=409,
            code="username_exists",
        ) from exc
    user = AuthenticatedUser(username=username, role="user", token_hash="")
    token, expires_at = create_auth_session(db, user)
    return {
        "access_token": token,
        "expires_at": expires_at,
        "user": {"username": username, "role": "user"},
    }


@router.get("/me", response_model=AuthUserResponse)
def get_me(user: AuthenticatedUser = Depends(get_current_user)) -> dict:
    return {"username": user.username, "role": user.role}


@router.post("/logout", status_code=204)
def logout(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    revoke_auth_session(db, user.token_hash)
