from __future__ import annotations

import base64
from pathlib import Path

from backend.app.core.config import Settings


class ArtifactStorage:
    def __init__(self, settings: Settings) -> None:
        self.root = settings.artifacts_path
        self.root.mkdir(parents=True, exist_ok=True)

    def save_portrait(self, session_id: str, image_bgr_bytes: bytes, ext: str = "jpg") -> Path:
        session_dir = self.root / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        path = session_dir / f"portrait.{ext}"
        path.write_bytes(image_bgr_bytes)
        return path

    def save_portrait_b64(self, session_id: str, data_url_or_b64: str) -> Path:
        raw = data_url_or_b64
        if "," in raw and raw.startswith("data:"):
            raw = raw.split(",", 1)[1]
        data = base64.b64decode(raw)
        return self.save_portrait(session_id, data)
