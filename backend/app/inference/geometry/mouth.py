from __future__ import annotations

import math
from typing import Sequence


def _dist(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2)


def mouth_aspect_ratio(
    upper: Sequence[float],
    lower: Sequence[float],
    left: Sequence[float],
    right: Sequence[float],
) -> float:
    """Vertical / horizontal mouth opening ratio."""
    vertical = _dist(upper, lower)
    horizontal = _dist(left, right)
    if horizontal == 0:
        return 0.0
    return vertical / horizontal


def smile_score(
    left_mouth: Sequence[float],
    right_mouth: Sequence[float],
    left_eye: Sequence[float],
    right_eye: Sequence[float],
    nose: Sequence[float],
) -> float:
    """
    Composite smile signal:
    - wider mouth vs eye distance
    - lip corners rising toward eye line (lower y in image coords = higher on face)
    """
    mouth_w = _dist(left_mouth, right_mouth)
    eye_w = _dist(left_eye, right_eye)
    width_ratio = mouth_w / eye_w if eye_w else 0.0

    eye_mid_y = (left_eye[1] + right_eye[1]) / 2.0
    corner_y = (left_mouth[1] + right_mouth[1]) / 2.0
    # Positive when corners move up (smaller y) relative to eyes/nose
    lift = eye_mid_y - corner_y
    nose_to_mouth = corner_y - nose[1]

    # Blend width + corner lift; scale into a usable 0..~1-ish range
    return float(width_ratio + 2.5 * lift - 0.15 * max(0.0, nose_to_mouth))


def update_mouth_open(
    state: dict,
    mar: float,
    open_delta: float = 0.08,
    return_slack: float = 0.035,
    min_open_frames: int = 2,
) -> bool:
    """
    Relative mouth-open: MAR rises above baseline, then returns.
    Works across face shapes without hard absolute thresholds.
    """
    if state.get("mar_baseline") is None:
        state["mar_baseline"] = mar
        state["mouth_phase"] = "idle"
        state["open_frames"] = 0
        return False

    if state.get("mouth_phase") == "idle":
        state["mar_baseline"] = state["mar_baseline"] * 0.9 + mar * 0.1

    baseline = float(state["mar_baseline"])
    delta = mar - baseline

    if state.get("mouth_phase") == "idle":
        if delta >= open_delta:
            state["mouth_phase"] = "open"
            state["open_frames"] = 1
        return False

    # phase == open
    state["open_frames"] = int(state.get("open_frames", 0)) + 1
    if state["open_frames"] >= min_open_frames and delta <= return_slack:
        state["mouth_phase"] = "idle"
        state["mar_baseline"] = mar
        state["open_frames"] = 0
        return True
    return False


def update_smile(
    state: dict,
    score: float,
    smile_delta: float = 0.045,
    hold_frames: int = 3,
) -> bool:
    """
    Relative smile: score rises above adaptive baseline and holds briefly.
    """
    if state.get("smile_baseline") is None:
        state["smile_baseline"] = score
        state["smile_frames"] = 0
        return False

    # Adapt baseline only while not smiling hard
    baseline = float(state["smile_baseline"])
    if score < baseline + smile_delta * 0.5:
        state["smile_baseline"] = baseline * 0.92 + score * 0.08
        baseline = float(state["smile_baseline"])

    if score >= baseline + smile_delta:
        state["smile_frames"] = int(state.get("smile_frames", 0)) + 1
        if state["smile_frames"] >= hold_frames:
            state["smile_frames"] = 0
            state["smile_baseline"] = score
            return True
        return False

    state["smile_frames"] = 0
    return False
