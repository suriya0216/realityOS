from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

from perception.engine import PerceptionSample


@dataclass
class BehavioralMetrics:
    engagement_score: float
    crowd_stability_score: float
    risk_index: float
    engagement_drop: bool
    abnormal_spike: bool


class BehavioralIntelligenceEngine:
    def __init__(self, rolling_window_seconds: int = 300, target_count: int = 30) -> None:
        self.window = deque(maxlen=rolling_window_seconds)
        self.engagement_window = deque(maxlen=rolling_window_seconds)
        self.target_count = max(target_count, 1)

    def update(self, perception: PerceptionSample) -> BehavioralMetrics:
        self.window.append(perception)

        counts = np.array([item.people_count for item in self.window], dtype=float)
        motions = np.array([item.motion_intensity for item in self.window], dtype=float)

        engagement_score = self._compute_engagement(counts, motions)
        crowd_stability = self._compute_stability(counts)

        self.engagement_window.append(engagement_score)
        engagement_drop = self._detect_engagement_drop(engagement_score)
        abnormal_spike = self._detect_abnormal_spike(counts, perception.people_count)

        risk_index = self._compute_risk(
            people_count=perception.people_count,
            motion_intensity=perception.motion_intensity,
            engagement_score=engagement_score,
            crowd_stability=crowd_stability,
            density_level=perception.density_level,
            motions=motions,
            engagement_drop=engagement_drop,
            abnormal_spike=abnormal_spike,
        )

        return BehavioralMetrics(
            engagement_score=engagement_score,
            crowd_stability_score=crowd_stability,
            risk_index=risk_index,
            engagement_drop=engagement_drop,
            abnormal_spike=abnormal_spike,
        )

    def _compute_engagement(self, counts: np.ndarray, motions: np.ndarray) -> float:
        # Engagement is modeled as short-term retention/consistency with a small motion component.
        # This keeps engagement high for stable low-density scenes (ex: 1 engaged attendee),
        # and decreases engagement when crowd presence drops sharply.
        if len(counts) == 0:
            return 0.0

        current = float(counts[-1])
        if current <= 0:
            return 0.0

        motion_factor = float(np.clip(np.mean(motions), 0.0, 1.0))
        retention = 1.0

        if len(counts) >= 20:
            latest = float(np.mean(counts[-10:]))
            previous = float(np.mean(counts[-20:-10]))
            if previous > 0:
                drop_ratio = float(np.clip((previous - latest) / previous, 0.0, 1.0))
                retention = 1.0 - drop_ratio

        score = (0.85 * retention) + (0.15 * motion_factor)
        return float(np.clip(score, 0.0, 1.0))

    def _compute_stability(self, counts: np.ndarray) -> float:
        if len(counts) < 2:
            return 1.0

        mean = np.mean(counts)
        stdev = np.std(counts)
        if mean <= 0:
            return 0.0

        instability = stdev / max(mean, 1.0)
        return float(np.clip(1.0 - instability, 0.0, 1.0))

    def _compute_risk(
        self,
        *,
        people_count: int,
        motion_intensity: float,
        engagement_score: float,
        crowd_stability: float,
        density_level: str,
        motions: np.ndarray,
        engagement_drop: bool,
        abnormal_spike: bool,
    ) -> float:
        # Risk should remain minimal for very small crowds (ex: a single attendee),
        # and should increase primarily with density, instability, disengagement, and anomalous spikes.
        if people_count <= 0:
            return 0.0

        density_risk = {"LOW": 0.05, "MEDIUM": 0.45, "HIGH": 0.85}.get(density_level, 0.35)
        motion_volatility = float(np.clip(np.std(motions), 0.0, 1.0)) if len(motions) > 2 else 0.0

        motion_spike_risk = 0.0
        if len(motions) >= 6:
            baseline_motion = float(np.mean(motions[-6:-1]))
            spike = max(0.0, float(motion_intensity) - baseline_motion)
            motion_spike_risk = float(np.clip(spike / 0.5, 0.0, 1.0)) * 0.18

        risk = (
            (0.45 * (1.0 - engagement_score))
            + (0.25 * (1.0 - crowd_stability))
            + (0.2 * density_risk)
            + (0.1 * motion_volatility)
            + motion_spike_risk
        )

        if engagement_drop:
            risk += 0.08
        if abnormal_spike:
            risk += 0.12

        risk = float(np.clip(risk, 0.0, 1.0))

        # Guardrail: with <=1 person and no clear anomaly signals, risk must stay in the safe zone.
        if people_count <= 1:
            anomaly = abnormal_spike or engagement_drop or (motion_intensity >= 0.85) or (engagement_score <= 0.2)
            if not anomaly and engagement_score >= 0.7 and motion_intensity <= 0.75:
                risk = min(risk, 0.10)

        return float(np.clip(risk, 0.0, 1.0))

    def _detect_engagement_drop(self, current_engagement: float) -> bool:
        if len(self.engagement_window) < 30:
            return False

        baseline = float(np.mean(list(self.engagement_window)[-30:-10]))
        return current_engagement < (baseline * 0.82)

    def _detect_abnormal_spike(self, counts: np.ndarray, current_count: int) -> bool:
        if len(counts) < 30:
            return False

        baseline = float(np.mean(counts[:-1]))
        deviation = float(np.std(counts[:-1]))
        threshold = baseline + (2.0 * max(deviation, 1.0))
        return current_count > threshold

