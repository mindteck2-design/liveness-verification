from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np

from backend.app.core.config import Settings
from backend.app.inference.detectors.antispoof import HeuristicAntiSpoof, SpoofResult
from backend.app.inference.detectors.landmarks_mediapipe import LandmarkExtractor, LandmarkSet
from backend.app.inference.detectors.quality import QualityAssessor, QualityResult
from backend.app.inference.detectors.yolo_face import FaceBox, YoloFaceDetector
from backend.app.inference.geometry.ear import average_ear, update_blink, update_double_blink
from backend.app.inference.geometry.mouth import (
    mouth_aspect_ratio,
    smile_score,
    update_mouth_open,
    update_smile,
)
from backend.app.inference.geometry.pitch_yaw import (
    is_face_centered,
    pitch_proxy,
    reset_motion_state,
    update_head_turn,
    update_look_up,
    update_nod,
    yaw_proxy,
)


@dataclass
class FrameAnalysis:
    face_count: int
    faces: list[FaceBox]
    primary_face: FaceBox | None
    quality: QualityResult
    spoof: SpoofResult
    landmarks: LandmarkSet | None
    gesture_passed: bool = False
    centered: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


class FramePipeline:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.detector = YoloFaceDetector(
            weights=settings.yolo_weights_path,
            conf=settings.yolo_conf,
            iou=settings.yolo_iou,
        )
        self.landmarks = LandmarkExtractor(model_path=settings.face_landmarker_path)
        self.quality = QualityAssessor(
            min_luminance=settings.min_luminance,
            max_luminance=settings.max_luminance,
            min_laplacian_var=settings.min_laplacian_var,
            min_face_area_ratio=settings.min_face_area_ratio,
        )
        self.antispoof = HeuristicAntiSpoof(threshold=settings.spoof_threshold)
        self._loaded = False
        self._analyze_lock = Lock()

    def load(self) -> None:
        self.detector.load()
        self.landmarks.load()
        self._loaded = True

    @property
    def ready(self) -> bool:
        return self._loaded and (self.detector.ready or True)

    def analyze(
        self,
        frame_bgr: np.ndarray,
        *,
        challenge: str | None = None,
        motion_state: dict | None = None,
    ) -> FrameAnalysis:
        motion = motion_state if motion_state is not None else reset_motion_state()
        with self._analyze_lock:
            faces = self.detector.detect(frame_bgr)
            if self.settings.single_face_only and len(faces) > 1:
                faces = faces[:1]

            primary = faces[0] if faces else None
            quality = self.quality.assess(frame_bgr, primary)
            spoof = self.antispoof.score(frame_bgr, primary)
            landmarks = (
                self.landmarks.extract(frame_bgr) if primary is not None else None
            )

            centered = False
            gesture_passed = False
            meta: dict[str, Any] = {}

            if landmarks is not None:
                centered = is_face_centered(landmarks.nose)
                ear = average_ear(landmarks.left_ear_pts, landmarks.right_ear_pts)
                pitch = pitch_proxy(
                    landmarks.nose, landmarks.left_eye, landmarks.right_eye
                )
                yaw = yaw_proxy(
                    landmarks.nose, landmarks.left_eye, landmarks.right_eye
                )
                mar = mouth_aspect_ratio(
                    landmarks.mouth_upper,
                    landmarks.mouth_lower,
                    landmarks.mouth_left,
                    landmarks.mouth_right,
                )
                smile = smile_score(
                    landmarks.mouth_left,
                    landmarks.mouth_right,
                    landmarks.left_eye,
                    landmarks.right_eye,
                    landmarks.nose,
                )
                meta.update(
                    {
                        "ear": float(ear),
                        "pitch": float(pitch),
                        "yaw": float(yaw),
                        "mar": float(mar),
                        "smile": float(smile),
                    }
                )

                if challenge == "blink":
                    gesture_passed = update_blink(motion, ear)
                elif challenge == "blinkTwice":
                    gesture_passed = update_double_blink(motion, ear)
                elif challenge == "nod":
                    gesture_passed = update_nod(motion, pitch)
                elif challenge == "lookUp":
                    gesture_passed = update_look_up(motion, pitch)
                elif challenge == "turnLeft":
                    gesture_passed = update_head_turn(motion, yaw, "left")
                elif challenge == "turnRight":
                    gesture_passed = update_head_turn(motion, yaw, "right")
                elif challenge == "smile":
                    gesture_passed = update_smile(motion, smile)
                elif challenge == "mouthOpen":
                    gesture_passed = update_mouth_open(motion, mar)

            meta["motion_state"] = motion

            return FrameAnalysis(
                face_count=len(faces),
                faces=faces,
                primary_face=primary,
                quality=quality,
                spoof=spoof,
                landmarks=landmarks,
                gesture_passed=gesture_passed,
                centered=centered,
                meta=meta,
            )


_pipeline: FramePipeline | None = None


def get_pipeline() -> FramePipeline:
    if _pipeline is None:
        raise RuntimeError("FramePipeline not initialized")
    return _pipeline


def init_pipeline(settings: Settings) -> FramePipeline:
    global _pipeline
    _pipeline = FramePipeline(settings)
    _pipeline.load()
    return _pipeline


def model_status() -> dict[str, Any]:
    if _pipeline is None:
        return {"loaded": False}
    return {
        "loaded": _pipeline.ready,
        "yolo": _pipeline.detector.ready,
        "landmarks": _pipeline.landmarks.ready,
        "landmark_mode": getattr(_pipeline.landmarks, "_mode", "none"),
        "weights": str(_pipeline.detector.weights),
        "weights_exist": Path(_pipeline.detector.weights).exists(),
        "face_landmarker": str(_pipeline.landmarks.model_path),
        "face_landmarker_exists": Path(_pipeline.landmarks.model_path).exists(),
    }
