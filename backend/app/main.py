from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.routes import frames, health, results, sessions
from backend.app.core.config import get_settings
from backend.app.core.errors import register_exception_handlers
from backend.app.core.logging import setup_logging
from backend.app.domain.models import init_db
from backend.app.inference.pipeline import init_pipeline


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    setup_logging()
    settings.artifacts_path.mkdir(parents=True, exist_ok=True)
    settings.artifacts_path.parent.mkdir(parents=True, exist_ok=True)
    init_db(settings.database_url)
    init_pipeline(settings)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Verifly Liveness API",
        version="1.0.0",
        lifespan=lifespan,
    )

    # Dev-friendly CORS: listed origins + common local Vite hosts
    origins = list(
        dict.fromkeys(
            [
                *settings.cors_origins,
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:4173",
                "http://127.0.0.1:4173",
            ]
        )
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(sessions.router)
    app.include_router(frames.router)
    app.include_router(results.router)
    return app


app = create_app()
