from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from backend.app.inference.detectors.yolo_face import FaceBox


@dataclass
class QualityResult:
    ok: bool
    luminance: float
    blur_var: float
    face_area_ratio: float
    level: str  # ok | dark | bright | blurry | small_face
    message: str


class QualityAssessor:
    def __init__(
        self,
        min_luminance: float = 45.0,
        max_luminance: float = 210.0,
        min_laplacian_var: float = 40.0,
        min_face_area_ratio: float = 0.04,
    ) -> None:
        self.min_luminance = min_luminance
        self.max_luminance = max_luminance
        self.min_laplacian_var = min_laplacian_var
        self.min_face_area_ratio = min_face_area_ratio

    def assess(self, frame_bgr: np.ndarray, face: FaceBox | None) -> QualityResult:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape[:2]
        frame_area = float(h * w) or 1.0

        if face is not None:
            x1, y1, x2, y2 = face.as_xyxy()
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            roi = gray[y1:y2, x1:x2]
            face_area_ratio = face.area / frame_area
        else:
            roi = gray
            face_area_ratio = 0.0

        if roi.size == 0:
            roi = gray

        luminance = float(np.mean(roi))
        blur_var = float(cv2.Laplacian(roi, cv2.CV_64F).var())

        if face is None:
            return QualityResult(
                ok=False,
                luminance=luminance,
                blur_var=blur_var,
                face_area_ratio=0.0,
                level="small_face",
                message="No face detected — center yourself in the oval",
            )
        if luminance < self.min_luminance:
            return QualityResult(
                False, luminance, blur_var, face_area_ratio, "dark",
                "Lighting too dark — face a brighter area",
            )
        if luminance > self.max_luminance:
            return QualityResult(
                False, luminance, blur_var, face_area_ratio, "bright",
                "Lighting too bright — reduce glare",
            )
        if blur_var < self.min_laplacian_var:
            return QualityResult(
                False, luminance, blur_var, face_area_ratio, "blurry",
                "Image too blurry — hold still",
            )
        if face_area_ratio < self.min_face_area_ratio:
            return QualityResult(
                False, luminance, blur_var, face_area_ratio, "small_face",
                "Move closer — face too small in frame",
            )
        return QualityResult(True, luminance, blur_var, face_area_ratio, "ok", "")
