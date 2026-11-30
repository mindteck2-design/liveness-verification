from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChallengeView(BaseModel):
    id: str
    title: str
    desc: str
    state: str
    index: int


class SessionResponse(BaseModel):
    session_id: str
    status: str
    verdict: str
    instruction: str
    seconds_left: int
    active_index: int
    challenges: list[ChallengeView]
    passed_challenges: list[str]
    spoof_score: float = 0.0
    quality_ok: bool = False
    face_present: bool = False
    portrait_path: str | None = None
    quality: dict[str, Any] | None = None
    spoof: dict[str, Any] | None = None
    face: dict[str, Any] | None = None


class CaptureRequest(BaseModel):
    image_base64: str = Field(..., description="JPEG/PNG data URL or raw base64")


class ResultResponse(BaseModel):
    session_id: str
    status: str
    verdict: str
    passed_challenges: list[str]
    spoof_score: float
    instruction: str
    portrait_path: str | None = None
