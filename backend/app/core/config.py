from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = ROOT / "backend" / "configs" / "default.yaml"
DEV_ADMIN_USERNAME = "admin"
DEV_ADMIN_PASSWORD = "VeriflyDev!2026"


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data if isinstance(data, dict) else {}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = "verifly-liveness"
    app_env: str = "development"
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        validation_alias=AliasChoices("VERIFLY_CORS_ORIGINS", "CORS_ORIGINS"),
    )

    host: str = Field(
        default="0.0.0.0",
        validation_alias=AliasChoices("VERIFLY_HOST", "HOST"),
    )
    port: int = Field(default=8000, validation_alias=AliasChoices("VERIFLY_PORT", "PORT"))

    challenge_seconds: int = 20
    challenge_count: int = 6
    align_stable_ms: int = 1000
    max_frame_bytes: int = 2_500_000
    max_dimension: int = 1280
    frame_min_interval_ms: int = 80

    yolo_weights: str = "backend/models/yolov8n-face.pt"
    face_landmarker: str = "public/models/face_landmarker.task"
    yolo_conf: float = 0.45
    yolo_iou: float = 0.45
    single_face_only: bool = True
    spoof_threshold: float = 0.55
    min_face_area_ratio: float = 0.04
    min_luminance: float = 45.0
    max_luminance: float = 210.0
    min_laplacian_var: float = 40.0

    database_url: str = Field(
        default="sqlite:///./backend/data/liveness.db",
        validation_alias=AliasChoices("VERIFLY_DATABASE_URL", "DATABASE_URL"),
    )
    artifacts_dir: str = Field(
        default="backend/data/artifacts",
        validation_alias=AliasChoices("VERIFLY_ARTIFACTS_DIR", "ARTIFACTS_DIR"),
    )
    seed_demo_data: bool = Field(
        default=True,
        validation_alias=AliasChoices("SEED_DEMO_DATA", "VERIFLY_SEED_DEMO_DATA"),
    )
    admin_username: str = Field(
        default="",
        validation_alias=AliasChoices("VERIFLY_ADMIN_USERNAME", "ADMIN_USERNAME"),
    )
    admin_password: str = Field(
        default="",
        validation_alias=AliasChoices("VERIFLY_ADMIN_PASSWORD", "ADMIN_PASSWORD"),
    )

    @property
    def yolo_weights_path(self) -> Path:
        path = Path(self.yolo_weights)
        return path if path.is_absolute() else ROOT / path

    @property
    def face_landmarker_path(self) -> Path:
        path = Path(self.face_landmarker)
        return path if path.is_absolute() else ROOT / path

    @property
    def artifacts_path(self) -> Path:
        path = Path(self.artifacts_dir)
        return path if path.is_absolute() else ROOT / path


def _from_yaml(cfg: dict[str, Any]) -> dict[str, Any]:
    app = cfg.get("app", {})
    server = cfg.get("server", {})
    session = cfg.get("session", {})
    inference = cfg.get("inference", {})
    database = cfg.get("database", {})
    storage = cfg.get("storage", {})
    return {
        "app_name": app.get("name", "verifly-liveness"),
        "app_env": app.get("env", "development"),
        "cors_origins": app.get("cors_origins"),
        "host": server.get("host", "0.0.0.0"),
        "port": server.get("port", 8000),
        "challenge_seconds": session.get("challenge_seconds", 20),
        "challenge_count": session.get("challenge_count", 6),
        "align_stable_ms": session.get("align_stable_ms", 1000),
        "max_frame_bytes": session.get("max_frame_bytes", 2_500_000),
        "max_dimension": session.get("max_dimension", 1280),
        "frame_min_interval_ms": session.get("frame_min_interval_ms", 80),
        "yolo_weights": inference.get("yolo_weights", "backend/models/yolov8n-face.pt"),
        "face_landmarker": inference.get(
            "face_landmarker", "public/models/face_landmarker.task"
        ),
        "yolo_conf": inference.get("yolo_conf", 0.45),
        "yolo_iou": inference.get("yolo_iou", 0.45),
        "single_face_only": inference.get("single_face_only", True),
        "spoof_threshold": inference.get("spoof_threshold", 0.55),
        "min_face_area_ratio": inference.get("min_face_area_ratio", 0.04),
        "min_luminance": inference.get("min_luminance", 45.0),
        "max_luminance": inference.get("max_luminance", 210.0),
        "min_laplacian_var": inference.get("min_laplacian_var", 40.0),
        "database_url": database.get("url", "sqlite:///./backend/data/liveness.db"),
        "artifacts_dir": storage.get("artifacts_dir", "backend/data/artifacts"),
    }


@lru_cache
def get_settings() -> Settings:
    yaml_data = _from_yaml(_load_yaml(DEFAULT_CONFIG))
    environment_settings = Settings()
    for field_name in environment_settings.model_fields_set:
        yaml_data[field_name] = getattr(environment_settings, field_name)
    if (
        str(yaml_data.get("app_env", "")).lower() == "development"
        and not yaml_data.get("admin_username")
        and not yaml_data.get("admin_password")
    ):
        yaml_data["admin_username"] = DEV_ADMIN_USERNAME
        yaml_data["admin_password"] = DEV_ADMIN_PASSWORD
    return Settings(**{k: v for k, v in yaml_data.items() if v is not None})
