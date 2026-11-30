from __future__ import annotations

from functools import lru_cache

from backend.app.adapters.storage import ArtifactStorage
from backend.app.core.config import Settings, get_settings
from backend.app.domain.session_service import SessionService
from backend.app.inference.pipeline import get_pipeline


@lru_cache
def get_storage() -> ArtifactStorage:
    return ArtifactStorage(get_settings())


def get_session_service() -> SessionService:
    return SessionService(
        settings=get_settings(),
        pipeline=get_pipeline(),
        storage=get_storage(),
    )


def settings_dep() -> Settings:
    return get_settings()
