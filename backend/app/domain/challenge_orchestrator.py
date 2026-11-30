from __future__ import annotations

import json
import random
import time
from typing import Any

from backend.app.core.config import Settings
from backend.app.domain.liveness_policy import LivenessPolicy
from backend.app.domain.models import ChallengeType, SessionStatus
from backend.app.inference.geometry.pitch_yaw import reset_motion_state
from backend.app.inference.pipeline import FrameAnalysis

CHALLENGE_META = {
    ChallengeType.BLINK.value: {
        "title": "Blink",
        "desc": "Close and open your eyes once",
    },
    ChallengeType.BLINK_TWICE.value: {
        "title": "Blink twice",
        "desc": "Blink two times clearly",
    },
    ChallengeType.NOD.value: {
        "title": "Nod",
        "desc": "Look down briefly, then return to center",
    },
    ChallengeType.LOOK_UP.value: {
        "title": "Look up",
        "desc": "Tilt your head up, then face forward",
    },
    ChallengeType.TURN_LEFT.value: {
        "title": "Turn left",
        "desc": "Turn your head left, then face forward",
    },
    ChallengeType.TURN_RIGHT.value: {
        "title": "Turn right",
        "desc": "Turn your head right, then face forward",
    },
    ChallengeType.SMILE.value: {
        "title": "Smile",
        "desc": "Hold a natural smile briefly",
    },
    ChallengeType.MOUTH_OPEN.value: {
        "title": "Open mouth",
        "desc": "Open your mouth, then close it",
    },
}

CHALLENGE_ACTIONS = {
    "blink": "Blink once",
    "blinkTwice": "Blink twice",
    "nod": "Nod once",
    "lookUp": "Look up once",
    "turnLeft": "Turn your head left",
    "turnRight": "Turn your head right",
    "smile": "Smile and hold",
    "mouthOpen": "Open your mouth, then close",
}


def shuffle_challenges(count: int | None = None) -> list[str]:
    ids = [c.value for c in ChallengeType]
    random.shuffle(ids)
    if count is None or count >= len(ids):
        return ids
    return ids[: max(1, count)]


def challenge_instruction(challenge_id: str, index: int, total: int) -> str:
    action = CHALLENGE_ACTIONS.get(challenge_id, challenge_id)
    return f"Challenge {index + 1} of {total} — {action}"


class ChallengeOrchestrator:
    def __init__(self, settings: Settings, policy: LivenessPolicy) -> None:
        self.settings = settings
        self.policy = policy

    def now_ms(self) -> int:
        return int(time.time() * 1000)

    def begin_challenge(self, session_row: Any, index: int) -> None:
        order = json.loads(session_row.challenge_order)
        session_row.active_index = index
        session_row.status = SessionStatus.CHALLENGE_ACTIVE.value
        session_row.deadline_ms = self.now_ms() + self.settings.challenge_seconds * 1000
        session_row.motion_state = json.dumps(reset_motion_state())
        session_row.instruction = challenge_instruction(
            order[index], index, len(order)
        )
        session_row.seconds_left = self.settings.challenge_seconds

    def apply_frame(self, session_row: Any, analysis: FrameAnalysis) -> dict[str, Any]:
        order = json.loads(session_row.challenge_order)
        passed = set(json.loads(session_row.passed_challenges))
        motion = json.loads(session_row.motion_state or "{}")
        if not motion:
            motion = reset_motion_state()

        analysis.meta["motion_state"] = motion
        challenge = None
        if session_row.status == SessionStatus.CHALLENGE_ACTIVE.value and order:
            challenge = order[session_row.active_index]

        session_row.face_present = analysis.face_count > 0
        session_row.quality_ok = analysis.quality.ok
        session_row.spoof_score = analysis.spoof.score
        session_row.motion_state = json.dumps(motion)

        events: list[str] = []
        now = self.now_ms()

        if session_row.status == SessionStatus.ALIGNING.value:
            if analysis.quality.level != "ok" and analysis.face_count == 0:
                session_row.instruction = analysis.quality.message or "Position your face in the frame"
                session_row.align_since_ms = None
            elif self.policy.allow_align_progress(analysis):
                if session_row.align_since_ms is None:
                    session_row.align_since_ms = now
                elif now - session_row.align_since_ms >= self.settings.align_stable_ms:
                    self.begin_challenge(session_row, 0)
                    events.append("challenge_started")
                else:
                    session_row.instruction = "Position your face in the frame"
            else:
                session_row.align_since_ms = None
                session_row.instruction = (
                    analysis.quality.message or "Position your face in the frame"
                )

        elif session_row.status == SessionStatus.CHALLENGE_ACTIVE.value:
            deadline = session_row.deadline_ms or now
            session_row.seconds_left = max(0, int((deadline - now) / 1000))
            if now > deadline:
                session_row.status = SessionStatus.CHALLENGE_FAILED.value
                session_row.instruction = "Challenge timed out — retry this step"
                events.append("challenge_timeout")
            elif not analysis.face_count:
                session_row.instruction = "No face detected — center yourself in the oval"
            elif not self.policy.allow_challenge_progress(analysis):
                session_row.instruction = (
                    analysis.quality.message
                    or challenge_instruction(challenge, session_row.active_index, len(order))
                )
            else:
                session_row.instruction = challenge_instruction(
                    challenge, session_row.active_index, len(order)
                )
                if analysis.gesture_passed:
                    passed.add(challenge)
                    session_row.passed_challenges = json.dumps(sorted(passed))
                    events.append("challenge_passed")
                    next_idx = session_row.active_index + 1
                    if next_idx >= len(order):
                        if self.policy.final_pass(True, analysis.spoof.score):
                            session_row.status = SessionStatus.VERIFIED.value
                            session_row.verdict = "passed"
                            session_row.instruction = (
                                "Liveness verified — you may capture a portrait"
                            )
                            session_row.deadline_ms = None
                            session_row.seconds_left = 0
                            events.append("session_verified")
                        else:
                            session_row.status = SessionStatus.CHALLENGE_FAILED.value
                            session_row.instruction = (
                                "Anti-spoof check failed — retry session"
                            )
                            events.append("spoof_failed")
                    else:
                        self.begin_challenge(session_row, next_idx)
                        events.append("challenge_started")

        elif session_row.status == SessionStatus.VERIFIED.value:
            session_row.instruction = "Liveness verified — you may capture a portrait"
            session_row.seconds_left = 0

        elif session_row.status == SessionStatus.CHALLENGE_FAILED.value:
            session_row.instruction = "Challenge timed out — retry this step"
            session_row.seconds_left = 0

        return {
            "events": events,
            "active_challenge": order[session_row.active_index] if order else None,
            "passed": sorted(passed),
            "order": order,
        }
