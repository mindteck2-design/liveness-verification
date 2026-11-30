from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class FaceBox:
    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float

    @property
    def area(self) -> int:
        return max(0, self.x2 - self.x1) * max(0, self.y2 - self.y1)

    def as_xyxy(self) -> tuple[int, int, int, int]:
        return self.x1, self.y1, self.x2, self.y2


class YoloFaceDetector:
    """Ultralytics YOLO face detector with thread-safe predict."""

    def __init__(
        self,
        weights: Path,
        conf: float = 0.45,
        iou: float = 0.45,
        device: str | None = None,
    ) -> None:
        self.weights = Path(weights)
        self.conf = conf
        self.iou = iou
        self.device = device
        self._model: Any = None
        self._lock = Lock()
        self._fallback = False

    def load(self) -> None:
        try:
            from ultralytics import YOLO

            if self.weights.exists():
                self._model = YOLO(str(self.weights))
            else:
                # Fall back to general nano weights; still usable for person/face-like boxes
                logger.warning(
                    "YOLO face weights missing at %s — using yolov8n.pt fallback",
                    self.weights,
                )
                self._model = YOLO("yolov8n.pt")
                self._fallback = True
            logger.info("YOLO loaded weights=%s fallback=%s", self.weights, self._fallback)
        except Exception as exc:  # noqa: BLE001
            logger.exception("YOLO load failed: %s", exc)
            self._model = None
            self._fallback = True

    @property
    def ready(self) -> bool:
        return self._model is not None

    def detect(self, frame_bgr: np.ndarray) -> list[FaceBox]:
        if self._model is None:
            return self._haar_fallback(frame_bgr)

        with self._lock:
            results = self._model.predict(
                source=frame_bgr,
                conf=self.conf,
                iou=self.iou,
                verbose=False,
                device=self.device,
            )

        boxes: list[FaceBox] = []
        if not results:
            return boxes

        result = results[0]
        if result.boxes is None:
            return boxes

        names = result.names or {}
        for box in result.boxes:
            cls_id = int(box.cls[0]) if box.cls is not None else -1
            label = str(names.get(cls_id, "")).lower()
            # Face-specific weights: accept all; general COCO: prefer person
            if self._fallback and label not in {"person", "face", ""}:
                continue
            xyxy = box.xyxy[0].tolist()
            conf = float(box.conf[0]) if box.conf is not None else 0.0
            x1, y1, x2, y2 = [int(v) for v in xyxy]
            # For person fallback, use upper-body crop as face proxy
            if self._fallback and label == "person":
                y2 = y1 + max(1, int((y2 - y1) * 0.45))
            boxes.append(FaceBox(x1=x1, y1=y1, x2=x2, y2=y2, confidence=conf))

        boxes.sort(key=lambda b: b.confidence, reverse=True)
        return boxes

    def _haar_fallback(self, frame_bgr: np.ndarray) -> list[FaceBox]:
        import cv2

        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
        out: list[FaceBox] = []
        for x, y, w, h in faces:
            out.append(FaceBox(x1=int(x), y1=int(y), x2=int(x + w), y2=int(y + h), confidence=0.5))
        return out
