from __future__ import annotations

import time
from typing import Sequence


def pitch_proxy(nose: Sequence[float], left_eye: Sequence[float], right_eye: Sequence[float]) -> float:
    eye_mid_y = (left_eye[1] + right_eye[1]) / 2.0
    return nose[1] - eye_mid_y


def yaw_proxy(nose: Sequence[float], left_eye: Sequence[float], right_eye: Sequence[float]) -> float:
    eye_mid_x = (left_eye[0] + right_eye[0]) / 2.0
    return nose[0] - eye_mid_x


def is_face_centered(
    nose: Sequence[float],
    tolerance: float = 0.18,
    target_y: float = 0.42,
) -> bool:
    return abs(nose[0] - 0.5) < tolerance and abs(nose[1] - target_y) < tolerance


def update_look_up(
    state: dict,
    pitch: float,
    up_delta: float = 0.03,
    return_slack: float = 0.016,
    min_up_ms: int = 140,
) -> bool:
    """Pass when head tilts up (pitch decreases) then returns."""
    if state.get("baseline") is None:
        state["baseline"] = pitch
        state["phase"] = "idle"
        return False

    if state.get("phase") == "idle":
        state["baseline"] = state["baseline"] * 0.95 + pitch * 0.05

    delta = pitch - state["baseline"]

    if state.get("phase") == "idle":
        if delta < -up_delta:
            state["phase"] = "up"
            state["armed_at"] = time.time() * 1000
        return False

    held = (time.time() * 1000) - state.get("armed_at", 0) >= min_up_ms
    if held and abs(delta) < return_slack:
        state["phase"] = "idle"
        state["baseline"] = pitch
        return True

    if delta > up_delta:
        state["phase"] = "idle"
    return False


def update_nod(
    state: dict,
    pitch: float,
    down_delta: float = 0.035,
    return_slack: float = 0.018,
    min_down_ms: int = 120,
) -> bool:
    if state.get("baseline") is None:
        state["baseline"] = pitch
        state["phase"] = "idle"
        return False

    if state.get("phase") == "idle":
        state["baseline"] = state["baseline"] * 0.95 + pitch * 0.05

    delta = pitch - state["baseline"]

    if state.get("phase") == "idle":
        if delta > down_delta:
            state["phase"] = "down"
            state["armed_at"] = time.time() * 1000
        return False

    held = (time.time() * 1000) - state.get("armed_at", 0) >= min_down_ms
    if held and delta < return_slack:
        state["phase"] = "idle"
        state["baseline"] = pitch
        return True

    if delta < -down_delta:
        state["phase"] = "idle"
    return False


def update_head_turn(
    state: dict,
    yaw: float,
    direction: str,
    turn_delta: float = 0.028,
    return_slack: float = 0.012,
    min_turn_ms: int = 180,
) -> bool:
    if state.get("baseline") is None:
        state["baseline"] = yaw
        state["phase"] = "idle"
        return False

    if state.get("phase") == "idle":
        state["baseline"] = state["baseline"] * 0.92 + yaw * 0.08

    delta = yaw - state["baseline"]
    toward = delta > turn_delta if direction == "left" else delta < -turn_delta
    opposite = delta < -turn_delta if direction == "left" else delta > turn_delta

    if state.get("phase") == "idle":
        if toward:
            state["phase"] = "turned"
            state["armed_at"] = time.time() * 1000
        return False

    held = (time.time() * 1000) - state.get("armed_at", 0) >= min_turn_ms
    if held and abs(delta) < return_slack:
        state["phase"] = "idle"
        state["baseline"] = yaw
        return True

    if opposite:
        state["phase"] = "idle"
    return False


def reset_motion_state() -> dict:
    return {
        "eyes_closed": False,
        "baseline": None,
        "phase": "idle",
        "armed_at": 0,
        "blink_count": 0,
        "mouth_open": False,
        "mouth_phase": "idle",
        "mar_baseline": None,
        "open_frames": 0,
        "smile_baseline": None,
        "smile_frames": 0,
    }
