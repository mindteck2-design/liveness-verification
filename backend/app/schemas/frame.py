from __future__ import annotations

from pydantic import BaseModel, Field


class FrameBase64Request(BaseModel):
    image_base64: str = Field(..., description="JPEG data URL or raw base64")
    client_ts_ms: int | None = None
