#!/usr/bin/env python3
"""cv2 + YOLO lab harness using the same FramePipeline as the API."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2

from backend.app.core.config import get_settings
from backend.app.core.logging import setup_logging
from backend.app.domain.challenge_orchestrator import (
    ChallengeOrchestrator,
    challenge_instruction,
    shuffle_challenges,
)
from backend.app.domain.liveness_policy import LivenessPolicy
from backend.app.domain.models import SessionStatus
from backend.app.inference.geometry.pitch_yaw import reset_motion_state
from backend.app.inference.pipeline import FramePipeline


class LabSession:
    def __init__(self, settings) -> None:
        self.settings = settings
        self.order = shuffle_challenges()
        self.status = SessionStatus.ALIGNING.value
        self.active_index = 0
        self.passed: set[str] = set()
        self.deadline_ms: int | None = None
        self.align_since_ms: int | None = None
        self.instruction = "Position your face in the frame"
        self.seconds_left = 0
        self.motion_state = json.dumps(reset_motion_state())
        self.spoof_score = 0.0
        self.challenge_order = json.dumps(self.order)
        self.passed_challenges = "[]"
        self.face_present = False
        self.quality_ok = False
        self.verdict = "pending"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verifly lab webcam / video harness")
    parser.add_argument("--source", default="0", help="Camera index or video path")
    parser.add_argument("--headless", action="store_true", help="No GUI; process N frames")
    parser.add_argument("--frames", type=int, default=60, help="Frames in headless mode")
    args = parser.parse_args(argv)

    setup_logging()
    settings = get_settings()
    pipeline = FramePipeline(settings)
    pipeline.load()
    policy = LivenessPolicy(settings)
    orch = ChallengeOrchestrator(settings, policy)
    lab = LabSession(settings)

    source: int | str
    try:
        source = int(args.source)
    except ValueError:
        source = args.source

    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"Failed to open source={source}", file=sys.stderr)
        return 1

    print(f"Lab harness started source={source} challenges={lab.order}")
    processed = 0
    t0 = time.time()

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        processed += 1

        challenge = None
        if lab.status == SessionStatus.CHALLENGE_ACTIVE.value:
            challenge = lab.order[lab.active_index]

        motion = json.loads(lab.motion_state or "{}") or reset_motion_state()
        analysis = pipeline.analyze(
            frame, challenge=challenge, motion_state=motion
        )
        lab.motion_state = json.dumps(
            analysis.meta.get("motion_state", motion)
        )
        # Adapt LabSession to orchestrator duck-typing (string fields like ORM)
        outcome = orch.apply_frame(lab, analysis)
        lab.passed = set(json.loads(lab.passed_challenges))
        lab.order = json.loads(lab.challenge_order)

        fps = processed / max(1e-6, time.time() - t0)
        if analysis.primary_face:
            x1, y1, x2, y2 = analysis.primary_face.as_xyxy()
            cv2.rectangle(frame, (x1, y1), (x2, y2), (37, 99, 235), 2)

        overlay = [
            f"FPS {fps:.1f}",
            f"Status {lab.status}",
            lab.instruction[:60],
            f"Spoof {analysis.spoof.score:.2f} Quality {analysis.quality.level}",
        ]
        if lab.status == SessionStatus.CHALLENGE_ACTIVE.value:
            overlay.append(f"Timer {lab.seconds_left}s | {challenge}")

        y = 28
        for line in overlay:
            cv2.putText(
                frame, line, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2
            )
            y += 24

        if args.headless:
            if processed >= args.frames:
                print(
                    json.dumps(
                        {
                            "frames": processed,
                            "status": lab.status,
                            "passed": sorted(lab.passed),
                            "events": outcome.get("events"),
                        }
                    )
                )
                break
        else:
            cv2.imshow("verifly-lab", frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q")):
                break
            if key == ord("r") and lab.status == SessionStatus.CHALLENGE_FAILED.value:
                orch.begin_challenge(lab, lab.active_index)

    cap.release()
    if not args.headless:
        cv2.destroyAllWindows()
    pipeline.landmarks.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
