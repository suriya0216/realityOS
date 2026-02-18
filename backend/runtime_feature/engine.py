from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class RuntimeFeatureResult:
    system_type: str
    trend_direction: str
    predicted_people_5m: int
    predicted_risk_5m: float
    confidence: float
    rationale: str


class RuntimeFeatureEngine:
    def __init__(self, settings) -> None:
        self.settings = settings
        self._horizon_seconds = 300.0

    def predict(
        self,
        *,
        people_count: int,
        density_level: str,
        engagement_score: float,
        engagement_drop: bool,
        predicted_people_2m: int,
        risk_probability: float,
        series: Sequence[dict],
    ) -> RuntimeFeatureResult:
        people_slope = self._slope(series, "people_count")
        engagement_slope = self._slope(series, "engagement_score")
        risk_slope = self._slope(series, "risk_index")

        predicted_people_5m = int(
            round(
                self._clip(
                    people_count + (people_slope * self._horizon_seconds),
                    0,
                    9999,
                )
            )
        )
        predicted_risk_5m = float(
            self._clip(
                risk_probability + (risk_slope * self._horizon_seconds),
                0.0,
                1.0,
            )
        )

        trend_direction = self._trend_direction(people_slope=people_slope, risk_slope=risk_slope, engagement_slope=engagement_slope)
        system_type = self._system_type(
            density_level=density_level,
            engagement_drop=engagement_drop,
            risk_probability=risk_probability,
            predicted_risk_5m=predicted_risk_5m,
            predicted_people_5m=predicted_people_5m,
            predicted_people_2m=predicted_people_2m,
            trend_direction=trend_direction,
        )
        confidence = self._confidence(series_length=len(series), people_slope=people_slope, risk_slope=risk_slope, engagement_slope=engagement_slope)
        rationale = self._rationale(
            people_count=people_count,
            predicted_people_5m=predicted_people_5m,
            engagement_score=engagement_score,
            risk_probability=risk_probability,
            predicted_risk_5m=predicted_risk_5m,
            trend_direction=trend_direction,
            system_type=system_type,
        )

        return RuntimeFeatureResult(
            system_type=system_type,
            trend_direction=trend_direction,
            predicted_people_5m=predicted_people_5m,
            predicted_risk_5m=predicted_risk_5m,
            confidence=confidence,
            rationale=rationale,
        )

    @staticmethod
    def _clip(value: float, minimum: float, maximum: float) -> float:
        return max(minimum, min(maximum, value))

    def _slope(self, series: Sequence[dict], key: str, *, window: int = 90) -> float:
        if len(series) < 4:
            return 0.0

        points = list(series)[-window:]
        n = len(points)
        x_mean = (n - 1) / 2.0
        y_values = [float(point.get(key, 0.0)) for point in points]
        y_mean = sum(y_values) / n

        num = 0.0
        den = 0.0
        for index, y in enumerate(y_values):
            dx = index - x_mean
            dy = y - y_mean
            num += dx * dy
            den += dx * dx

        if den == 0.0:
            return 0.0
        return num / den

    def _trend_direction(self, *, people_slope: float, risk_slope: float, engagement_slope: float) -> str:
        growth_signal = people_slope > 0.03 or risk_slope > 0.0007
        decline_signal = people_slope < -0.03 and risk_slope < -0.0006
        engagement_drop_signal = engagement_slope < -0.0008

        if growth_signal and engagement_drop_signal:
            return "volatile-uptrend"
        if growth_signal:
            return "uptrend"
        if decline_signal:
            return "downtrend"
        if engagement_drop_signal:
            return "engagement-decline"
        return "stable"

    def _system_type(
        self,
        *,
        density_level: str,
        engagement_drop: bool,
        risk_probability: float,
        predicted_risk_5m: float,
        predicted_people_5m: int,
        predicted_people_2m: int,
        trend_direction: str,
    ) -> str:
        if risk_probability >= 0.72 or predicted_risk_5m >= 0.78:
            return "CRITICAL-RISK"

        high_density_projection = predicted_people_5m >= self.settings.density_high_threshold
        if density_level == "HIGH" or high_density_projection:
            return "CONGESTION-PRONE"

        if engagement_drop and (risk_probability >= 0.48 or predicted_risk_5m >= 0.55):
            return "ENGAGEMENT-DECLINE"

        if trend_direction in {"uptrend", "volatile-uptrend"} and predicted_people_2m > self.settings.density_medium_threshold:
            return "GROWTH-SURGE"

        if trend_direction == "downtrend":
            return "DISSIPATING-FLOW"

        return "STABLE-OPERATIONS"

    def _confidence(self, *, series_length: int, people_slope: float, risk_slope: float, engagement_slope: float) -> float:
        history_factor = min(1.0, series_length / 180.0)
        signal_factor = min(1.0, max(abs(people_slope) * 10.0, abs(risk_slope) * 500.0, abs(engagement_slope) * 200.0))
        score = 0.46 + (0.34 * history_factor) + (0.20 * signal_factor)
        return float(self._clip(score, 0.45, 0.97))

    def _rationale(
        self,
        *,
        people_count: int,
        predicted_people_5m: int,
        engagement_score: float,
        risk_probability: float,
        predicted_risk_5m: float,
        trend_direction: str,
        system_type: str,
    ) -> str:
        engagement_pct = int(round(engagement_score * 100))
        risk_now_pct = int(round(risk_probability * 100))
        risk_5m_pct = int(round(predicted_risk_5m * 100))
        return (
            f"System classified as {system_type}. Crowd={people_count}, 5m crowd forecast={predicted_people_5m}, "
            f"engagement={engagement_pct}%, risk now={risk_now_pct}%, risk 5m={risk_5m_pct}%, trend={trend_direction}."
        )
