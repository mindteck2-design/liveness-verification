from __future__ import annotations

from backend.app.core.config import Settings
from backend.app.inference.pipeline import FrameAnalysis


class LivenessPolicy:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def allow_align_progress(self, analysis: FrameAnalysis) -> bool:
        return (
            analysis.face_count == 1
            and analysis.quality.ok
            and analysis.centered
            and analysis.landmarks is not None
        )

    def allow_challenge_progress(self, analysis: FrameAnalysis) -> bool:
        return (
            analysis.face_count == 1
            and analysis.quality.ok
            and analysis.landmarks is not None
            and analysis.spoof.score >= (self.settings.spoof_threshold * 0.7)
        )

    def final_pass(self, all_challenges_passed: bool, spoof_score: float) -> bool:
        return all_challenges_passed and spoof_score >= self.settings.spoof_threshold
