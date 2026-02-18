from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

try:
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression
except Exception:  # pragma: no cover - dependency runtime issue
    RandomForestRegressor = None
    LinearRegression = None


@dataclass
class PredictionMetrics:
    predicted_people: int
    predicted_engagement: str
    risk_probability: float


class PredictionEngine:
    def __init__(self, forecast_horizon_seconds: int = 120) -> None:
        self.forecast_horizon_seconds = forecast_horizon_seconds

    def predict(self, series: Sequence[dict]) -> PredictionMetrics:
        if not series:
            return PredictionMetrics(predicted_people=0, predicted_engagement="LOW", risk_probability=0.2)

        counts = np.array([item["people_count"] for item in series], dtype=float)
        engagement = np.array([item["engagement_score"] for item in series], dtype=float)
        risk = np.array([item["risk_index"] for item in series], dtype=float)
        motion = np.array([item["motion_intensity"] for item in series], dtype=float)

        predicted_people = self._predict_people(counts, engagement, risk, motion)
        predicted_engagement = self._predict_engagement_label(engagement)
        risk_probability = self._predict_risk_probability(risk, counts, motion)

        return PredictionMetrics(
            predicted_people=predicted_people,
            predicted_engagement=predicted_engagement,
            risk_probability=risk_probability,
        )

    def _predict_people(self, counts: np.ndarray, engagement: np.ndarray, risk: np.ndarray, motion: np.ndarray) -> int:
        if len(counts) < 6 or LinearRegression is None:
            return int(max(0, round(counts[-1])))

        time_idx = np.arange(len(counts), dtype=float).reshape(-1, 1)

        lin_model = LinearRegression()
        lin_model.fit(time_idx, counts)
        linear_forecast = float(lin_model.predict([[len(counts) + self.forecast_horizon_seconds]])[0])

        forest_forecast = linear_forecast
        feature_matrix, target = self._build_people_training_data(counts, engagement, risk, motion)
        if len(feature_matrix) >= 12 and RandomForestRegressor is not None:
            forest = RandomForestRegressor(n_estimators=120, random_state=7)
            forest.fit(feature_matrix, target)
            latest_features = np.array(
                [[counts[-1], counts[-2], counts[-3], engagement[-1], risk[-1], motion[-1]]],
                dtype=float,
            )
            forest_forecast = float(forest.predict(latest_features)[0])

        mixed = (0.55 * linear_forecast) + (0.45 * forest_forecast)
        return int(max(0, round(mixed)))

    def _predict_engagement_label(self, engagement: np.ndarray) -> str:
        if len(engagement) < 8 or LinearRegression is None:
            forecast = float(engagement[-1])
        else:
            idx = np.arange(len(engagement), dtype=float).reshape(-1, 1)
            model = LinearRegression()
            model.fit(idx, engagement)
            forecast = float(model.predict([[len(engagement) + self.forecast_horizon_seconds]])[0])

        forecast = float(np.clip(forecast, 0.0, 1.0))
        if forecast < 0.35:
            return "LOW"
        if forecast < 0.7:
            return "MEDIUM"
        return "HIGH"

    def _predict_risk_probability(self, risk: np.ndarray, counts: np.ndarray, motion: np.ndarray) -> float:
        if len(risk) < 10:
            baseline = float(np.mean(risk[-3:])) if len(risk) >= 3 else float(risk[-1])
            return float(np.clip(baseline, 0.0, 1.0))

        if RandomForestRegressor is None:
            return float(np.clip(float(np.mean(risk[-10:])), 0.0, 1.0))

        features = np.column_stack((counts, motion, risk))
        target = risk
        model = RandomForestRegressor(n_estimators=90, random_state=11)
        model.fit(features, target)

        next_features = np.array([[counts[-1], motion[-1], risk[-1]]], dtype=float)
        forecast = float(model.predict(next_features)[0])
        return float(np.clip(forecast, 0.0, 1.0))

    def _build_people_training_data(
        self,
        counts: np.ndarray,
        engagement: np.ndarray,
        risk: np.ndarray,
        motion: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        rows = []
        target = []

        for idx in range(3, len(counts)):
            rows.append(
                [
                    counts[idx - 1],
                    counts[idx - 2],
                    counts[idx - 3],
                    engagement[idx - 1],
                    risk[idx - 1],
                    motion[idx - 1],
                ]
            )
            target.append(counts[idx])

        if not rows:
            return np.empty((0, 6), dtype=float), np.empty((0,), dtype=float)

        return np.array(rows, dtype=float), np.array(target, dtype=float)

