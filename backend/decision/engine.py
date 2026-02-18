from dataclasses import dataclass

from config import Settings
from intelligence.engine import BehavioralMetrics
from perception.engine import PerceptionSample
from prediction.engine import PredictionMetrics


@dataclass
class DecisionResult:
    decision: str
    confidence: float
    alert: bool


class DecisionEngine:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def decide(
        self,
        perception: PerceptionSample,
        behavior: BehavioralMetrics,
        prediction: PredictionMetrics,
    ) -> DecisionResult:
        if prediction.risk_probability >= self.settings.risk_alert_threshold or behavior.risk_index >= self.settings.risk_alert_threshold:
            confidence = max(prediction.risk_probability, behavior.risk_index)
            return DecisionResult(
                decision="High risk forecast. Trigger immediate on-ground alert and crowd mitigation workflow.",
                confidence=round(float(confidence), 3),
                alert=True,
            )

        if prediction.predicted_engagement == "LOW" or behavior.engagement_drop:
            confidence = max(0.55, 1.0 - behavior.engagement_score)
            return DecisionResult(
                decision="Engagement is dropping. Increase visual stimulation and launch interactive content.",
                confidence=round(float(min(confidence, 0.95)), 3),
                alert=False,
            )

        if perception.density_level == "HIGH" or prediction.predicted_people >= self.settings.density_high_threshold:
            confidence = max(0.6, prediction.predicted_people / max(self.settings.density_high_threshold * 1.5, 1))
            return DecisionResult(
                decision="Density is high. Open auxiliary space and redirect incoming flow to avoid congestion.",
                confidence=round(float(min(confidence, 0.95)), 3),
                alert=False,
            )

        confidence = max(0.5, 1.0 - behavior.risk_index)
        return DecisionResult(
            decision="Conditions are stable. Maintain current operations and keep monitoring live telemetry.",
            confidence=round(float(min(confidence, 0.9)), 3),
            alert=False,
        )

