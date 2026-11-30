from __future__ import annotations

import math
from typing import Sequence


def _dist(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2)


def eye_aspect_ratio(points: Sequence[Sequence[float]]) -> float:
    """points: 6 eye landmarks [p1..p6] in MediaPipe EAR order."""
    if len(points) < 6:
        return 0.0
    vertical1 = _dist(points[1], points[5])
    vertical2 = _dist(points[2], points[4])
    horizontal = _dist(points[0], points[3])
    if horizontal == 0:
        return 0.0
    return (vertical1 + vertical2) / (2.0 * horizontal)


def average_ear(left: Sequence[Sequence[float]], right: Sequence[Sequence[float]]) -> float:
    return (eye_aspect_ratio(left) + eye_aspect_ratio(right)) / 2.0


def update_blink(state: dict, ear: float, threshold: float = 0.2) -> bool:
    if ear < threshold:
        state["eyes_closed"] = True
        return False
    if state.get("eyes_closed"):
        state["eyes_closed"] = False
        return True
    return False


def update_double_blink(
    state: dict,
    ear: float,
    threshold: float = 0.2,
    needed: int = 2,
) -> bool:
    """Pass after `needed` complete blinks in the same challenge."""
    if update_blink(state, ear, threshold):
        state["blink_count"] = int(state.get("blink_count", 0)) + 1
        if state["blink_count"] >= needed:
            state["blink_count"] = 0
            return True
    return False
