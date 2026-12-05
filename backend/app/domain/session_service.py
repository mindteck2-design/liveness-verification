from __future__ import annotations

import json
import time
from typing import Any

import cv2
import numpy as np
from sqlalchemy.orm import Session

from backend.app.adapters.storage import ArtifactStorage
from backend.app.core.config import Settings
from backend.app.core.errors import AppError
from backend.app.domain.audit_service import AuditService
from backend.app.domain.challenge_orchestrator import (
    CHALLENGE_META,
    ChallengeOrchestrator,
    shuffle_challenges,
)
from backend.app.domain.liveness_policy import LivenessPolicy
from backend.app.domain.models import Artifact, LivenessSession, SessionStatus, Verdict
from backend.app.inference.geometry.pitch_yaw import reset_motion_state
from backend.app.inference.pipeline import FramePipeline


def _json_default(value: Any):
    if hasattr(value, "item"):
        return value.item()
    return str(value)


class SessionService:
    def __init__(
        self,
        settings: Settings,
        pipeline: FramePipeline,
        storage: ArtifactStorage,
    ) -> None:
        self.settings = settings
        self.pipeline = pipeline
        self.storage = storage
        self.policy = LivenessPolicy(settings)
        self.orchestrator = ChallengeOrchestrator(settings, self.policy)
        self.audit = AuditService()

    def create_session(self, db: Session) -> LivenessSession:
        order = shuffle_challenges(self.settings.challenge_count)
        row = LivenessSession(
            status=SessionStatus.ALIGNING.value,
            challenge_order=json.dumps(order),
            active_index=0,
            passed_challenges="[]",
            instruction="Position your face in the frame",
            motion_state=json.dumps(reset_motion_state()),
            verdict=Verdict.PENDING.value,
        )
        db.add(row)
        db.flush()
        self.audit.log_challenge(db, row.id, "session_created", detail=json.dumps(order))
        return row

    def get_session(self, db: Session, session_id: str) -> LivenessSession:
        row = db.get(LivenessSession, session_id)
        if row is None:
            raise AppError("Session not found", status_code=404, code="session_not_found")
        return row

    def retry_challenge(self, db: Session, session_id: str) -> LivenessSession:
        row = self.get_session(db, session_id)
        if row.status != SessionStatus.CHALLENGE_FAILED.value:
            raise AppError("No failed challenge to retry", code="invalid_state")
        self.orchestrator.begin_challenge(row, row.active_index)
        self.audit.log_challenge(
            db, row.id, "challenge_retry", challenge=json.loads(row.challenge_order)[row.active_index]
        )
        db.add(row)
        return row

    def process_frame(
        self,
        db: Session,
        session_id: str,
        frame_bgr: np.ndarray,
    ) -> dict[str, Any]:
        row = self.get_session(db, session_id)

        if row.status in {
            SessionStatus.VERIFIED.value,
            SessionStatus.CAPTURED.value,
            SessionStatus.CONFIRMED.value,
            SessionStatus.CHALLENGE_FAILED.value,
            SessionStatus.EXPIRED.value,
        }:
            return self.to_public(row)

        now = int(time.time() * 1000)

        if row.last_frame_at_ms and now - row.last_frame_at_ms < self.settings.frame_min_interval_ms:
            return self.to_public(row)

        # Resize if needed
        h, w = frame_bgr.shape[:2]
        max_dim = self.settings.max_dimension
        scale = min(1.0, max_dim / max(h, w))
        if scale < 1.0:
            frame_bgr = cv2.resize(frame_bgr, (int(w * scale), int(h * scale)))

        order = json.loads(row.challenge_order)
        challenge = None
        if row.status == SessionStatus.CHALLENGE_ACTIVE.value and order:
            challenge = order[row.active_index]

        motion = json.loads(row.motion_state or "{}") or reset_motion_state()
        try:
            analysis = self.pipeline.analyze(
                frame_bgr, challenge=challenge, motion_state=motion
            )
        except Exception as exc:  # noqa: BLE001
            raise AppError(
                f"Frame analysis failed: {exc}",
                status_code=500,
                code="analysis_failed",
            ) from exc

        # Persist updated motion (ensure JSON-safe primitives)
        motion_out = analysis.meta.get("motion_state", motion)
        row.motion_state = json.dumps(motion_out, default=_json_default)
        outcome = self.orchestrator.apply_frame(row, analysis)
        row.last_frame_at_ms = now
        row.spoof_score = float(analysis.spoof.score)

        self.audit.log_frame(
            db,
            row.id,
            face_count=int(analysis.face_count),
            quality_ok=bool(analysis.quality.ok),
            spoof_score=float(analysis.spoof.score),
            luminance=float(analysis.quality.luminance),
            blur_var=float(analysis.quality.blur_var),
        )
        for ev in outcome["events"]:
            self.audit.log_challenge(
                db,
                row.id,
                ev,
                challenge=outcome.get("active_challenge"),
            )

        db.add(row)
        public = self.to_public(row)
        public["quality"] = {
            "ok": bool(analysis.quality.ok),
            "level": str(analysis.quality.level),
            "message": str(analysis.quality.message or ""),
            "luminance": float(analysis.quality.luminance),
            "blur_var": float(analysis.quality.blur_var),
        }
        public["spoof"] = {
            "score": float(analysis.spoof.score),
            "is_live": bool(analysis.spoof.is_live),
            "method": str(analysis.spoof.method),
        }
        public["face"] = {
            "count": int(analysis.face_count),
            "present": bool(analysis.face_count > 0),
            "centered": bool(analysis.centered),
        }
        if analysis.primary_face:
            public["face"]["box"] = {
                "x1": int(analysis.primary_face.x1),
                "y1": int(analysis.primary_face.y1),
                "x2": int(analysis.primary_face.x2),
                "y2": int(analysis.primary_face.y2),
                "confidence": float(analysis.primary_face.confidence),
            }
        return public

    def capture(self, db: Session, session_id: str, image_b64: str) -> LivenessSession:
        row = self.get_session(db, session_id)
        if row.status not in {
            SessionStatus.VERIFIED.value,
            SessionStatus.CAPTURED.value,
        }:
            raise AppError("Capture not allowed until verified", code="invalid_state")
        path = self.storage.save_portrait_b64(session_id, image_b64)
        row.portrait_path = str(path)
        row.status = SessionStatus.CAPTURED.value
        row.instruction = "Review your portrait, then confirm or retake"
        db.add(Artifact(session_id=session_id, kind="portrait", path=str(path)))
        self.audit.log_challenge(db, session_id, "captured")
        return row

    def confirm(self, db: Session, session_id: str) -> LivenessSession:
        row = self.get_session(db, session_id)
        if row.status != SessionStatus.CAPTURED.value:
            raise AppError("Confirm requires a captured portrait", code="invalid_state")
        row.status = SessionStatus.CONFIRMED.value
        row.verdict = Verdict.PASSED.value
        row.instruction = "Portrait confirmed for verification"
        self.audit.log_challenge(db, session_id, "confirmed")
        db.add(row)
        return row

    def to_public(self, row: LivenessSession) -> dict[str, Any]:
        order = json.loads(row.challenge_order)
        passed = json.loads(row.passed_challenges)
        challenges = []
        for i, cid in enumerate(order):
            meta = CHALLENGE_META.get(cid, {"title": cid, "desc": ""})
            if cid in passed:
                state = "passed"
            elif (
                row.status == SessionStatus.CHALLENGE_FAILED.value
                and i == row.active_index
            ):
                state = "failed"
            elif (
                row.status == SessionStatus.CHALLENGE_ACTIVE.value
                and i == row.active_index
            ):
                state = "active"
            else:
                state = "pending"
            challenges.append(
                {
                    "id": cid,
                    "title": meta["title"],
                    "desc": meta["desc"],
                    "state": state,
                    "index": i,
                }
            )

        return {
            "session_id": row.id,
            "status": row.status,
            "verdict": row.verdict,
            "instruction": row.instruction,
            "seconds_left": row.seconds_left,
            "active_index": row.active_index,
            "challenges": challenges,
            "passed_challenges": passed,
            "spoof_score": row.spoof_score,
            "quality_ok": row.quality_ok,
            "face_present": row.face_present,
            "portrait_path": row.portrait_path,
        }
