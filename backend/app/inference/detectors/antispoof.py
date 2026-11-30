from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import cv2
import numpy as np

from backend.app.inference.detectors.yolo_face import FaceBox


@dataclass
class SpoofResult:
    score: float  # higher = more likely live
    is_live: bool
    method: str
    detail: str


class AntiSpoofDetector(Protocol):
    def score(self, frame_bgr: np.ndarray, face: FaceBox | None) -> SpoofResult: ...


class HeuristicAntiSpoof:
    """
    Baseline anti-spoof using texture / color variance heuristics.
    Replaceable by ONNX/YOLO-cls weights via config without domain changes.
    """

    def __init__(self, threshold: float = 0.55) -> None:
        self.threshold = threshold

    def score(self, frame_bgr: np.ndarray, face: FaceBox | None) -> SpoofResult:
        if face is None:
            return SpoofResult(0.0, False, "heuristic", "no_face")

        h, w = frame_bgr.shape[:2]
        x1, y1, x2, y2 = face.as_xyxy()
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return SpoofResult(0.0, False, "heuristic", "empty_roi")

        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        lap = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        color_std = float(np.std(roi.reshape(-1, 3), axis=0).mean())
        hist = cv2.calcHist([gray], [0], None, [32], [0, 256])
        hist = hist / (hist.sum() + 1e-6)
        entropy = float(-np.sum(hist * np.log2(hist + 1e-9)))

        # Normalize rough scores into 0..1 live likelihood
        texture = min(1.0, lap / 180.0)
        chroma = min(1.0, color_std / 45.0)
        info = min(1.0, entropy / 5.0)
        live_score = float(0.45 * texture + 0.30 * chroma + 0.25 * info)

        return SpoofResult(
            score=live_score,
            is_live=live_score >= self.threshold,
            method="heuristic",
            detail=f"lap={lap:.1f} chroma={color_std:.1f} entropy={entropy:.2f}",
        )
