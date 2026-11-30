from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# MediaPipe Face Mesh / Face Landmarker indices (same topology)
NOSE_TIP = 1
LEFT_EAR = [33, 160, 158, 133, 153, 144]
RIGHT_EAR = [362, 385, 387, 263, 373, 380]
LEFT_EYE_OUTER = 33
RIGHT_EYE_OUTER = 263
MOUTH_UPPER = 13
MOUTH_LOWER = 14
MOUTH_LEFT = 61
MOUTH_RIGHT = 291

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_TASK = ROOT / "public" / "models" / "face_landmarker.task"
BACKEND_TASK = ROOT / "backend" / "models" / "face_landmarker.task"


@dataclass
class LandmarkSet:
    points: list[tuple[float, float]]  # normalized x,y
    nose: tuple[float, float]
    left_eye: tuple[float, float]
    right_eye: tuple[float, float]
    left_ear_pts: list[tuple[float, float]]
    right_ear_pts: list[tuple[float, float]]
    mouth_upper: tuple[float, float]
    mouth_lower: tuple[float, float]
    mouth_left: tuple[float, float]
    mouth_right: tuple[float, float]


def _to_landmark_set(points: list[tuple[float, float]]) -> LandmarkSet:
    def pt(idx: int) -> tuple[float, float]:
        return points[idx]

    return LandmarkSet(
        points=points,
        nose=pt(NOSE_TIP),
        left_eye=pt(LEFT_EYE_OUTER),
        right_eye=pt(RIGHT_EYE_OUTER),
        left_ear_pts=[pt(i) for i in LEFT_EAR],
        right_ear_pts=[pt(i) for i in RIGHT_EAR],
        mouth_upper=pt(MOUTH_UPPER),
        mouth_lower=pt(MOUTH_LOWER),
        mouth_left=pt(MOUTH_LEFT),
        mouth_right=pt(MOUTH_RIGHT),
    )


class LandmarkExtractor:
    """
    Supports:
    1) MediaPipe Tasks FaceLandmarker (current packages — no mp.solutions)
    2) Legacy mp.solutions.face_mesh if still available
    """

    def __init__(self, model_path: Path | None = None) -> None:
        self.model_path = Path(model_path) if model_path else self._resolve_model()
        self._landmarker: Any = None
        self._face_mesh: Any = None
        self._mp_image_cls: Any = None
        self._mode = "none"
        self._lock = Lock()
        self._ready = False

    @staticmethod
    def _resolve_model() -> Path:
        if BACKEND_TASK.exists():
            return BACKEND_TASK
        return DEFAULT_TASK

    def load(self) -> None:
        if self._load_tasks_api():
            return
        if self._load_legacy_solutions():
            return
        logger.error(
            "No MediaPipe landmark backend available (tasks or solutions). "
            "Install a compatible mediapipe build and ensure face_landmarker.task exists."
        )
        self._ready = False

    def _load_tasks_api(self) -> bool:
        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            if not self.model_path.exists():
                logger.warning("Face landmarker model missing at %s", self.model_path)
                return False

            base_options = mp_python.BaseOptions(model_asset_path=str(self.model_path))
            options = vision.FaceLandmarkerOptions(
                base_options=base_options,
                running_mode=vision.RunningMode.IMAGE,
                num_faces=1,
                output_face_blendshapes=False,
                output_facial_transformation_matrixes=False,
            )
            self._landmarker = vision.FaceLandmarker.create_from_options(options)
            self._mp_image_cls = mp
            self._mode = "tasks"
            self._ready = True
            logger.info("MediaPipe FaceLandmarker (tasks) loaded from %s", self.model_path)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning("MediaPipe Tasks FaceLandmarker unavailable: %s", exc)
            self._landmarker = None
            return False

    def _load_legacy_solutions(self) -> bool:
        try:
            import mediapipe as mp

            if not hasattr(mp, "solutions"):
                return False
            self._face_mesh = mp.solutions.face_mesh.FaceMesh(
                static_image_mode=False,
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._mode = "solutions"
            self._ready = True
            logger.info("MediaPipe FaceMesh (legacy solutions) loaded")
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning("Legacy MediaPipe solutions unavailable: %s", exc)
            self._face_mesh = None
            return False

    @property
    def ready(self) -> bool:
        return self._ready

    def extract(self, frame_bgr: np.ndarray) -> LandmarkSet | None:
        if not self._ready:
            return None
        import cv2

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        with self._lock:
            if self._mode == "tasks":
                return self._extract_tasks(rgb)
            if self._mode == "solutions":
                return self._extract_solutions(rgb)
        return None

    def _extract_tasks(self, rgb: np.ndarray) -> LandmarkSet | None:
        mp = self._mp_image_cls
        # Contiguous uint8 RGB required
        rgb = np.ascontiguousarray(rgb)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect(mp_image)
        if not result.face_landmarks:
            return None
        lm = result.face_landmarks[0]
        points = [(float(p.x), float(p.y)) for p in lm]
        if len(points) < 300:
            return None
        return _to_landmark_set(points)

    def _extract_solutions(self, rgb: np.ndarray) -> LandmarkSet | None:
        result = self._face_mesh.process(rgb)
        if not result.multi_face_landmarks:
            return None
        lm = result.multi_face_landmarks[0].landmark
        points = [(float(p.x), float(p.y)) for p in lm]
        return _to_landmark_set(points)

    def close(self) -> None:
        if self._landmarker is not None:
            self._landmarker.close()
            self._landmarker = None
        if self._face_mesh is not None:
            self._face_mesh.close()
            self._face_mesh = None
        self._ready = False
        self._mode = "none"
