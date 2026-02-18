from decision.engine import DecisionResult
from intelligence.engine import BehavioralMetrics
from perception.engine import PerceptionSample
from prediction.engine import PredictionMetrics


class ExplainabilityEngine:
    def explain(
        self,
        perception: PerceptionSample,
        behavior: BehavioralMetrics,
        prediction: PredictionMetrics,
        decision: DecisionResult,
    ) -> str:
        engagement_pct = int(round(behavior.engagement_score * 100))
        risk_pct = int(round(prediction.risk_probability * 100))
        stability_pct = int(round(behavior.crowd_stability_score * 100))

        details = [
            f"People count is {perception.people_count} with {perception.density_level} density",
            f"motion intensity is {perception.motion_intensity:.2f}",
            f"engagement score is {engagement_pct}% and stability is {stability_pct}%",
            f"predicted crowd is {prediction.predicted_people} in the next 2 minutes",
            f"risk probability is {risk_pct}%",
        ]

        if behavior.engagement_drop:
            details.append("engagement drop trend was detected")

        if behavior.abnormal_spike:
            details.append("an abnormal crowd spike was observed")

        reason = "; ".join(details)
        return f"{reason}. Recommendation: {decision.decision}"

