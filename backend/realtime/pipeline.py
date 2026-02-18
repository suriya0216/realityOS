from __future__ import annotations

import asyncio
import csv
import io
import logging
import time
from collections import deque
from datetime import datetime

from alerts.notifier import AlertNotifier
from sqlalchemy import desc, select

from config import Settings
from database.db import SessionLocal
from database.models import AlertEvent, TelemetryRecord
from decision.engine import DecisionEngine
from explainability.engine import ExplainabilityEngine
from intelligence.engine import BehavioralIntelligenceEngine
from models.schemas import AlertEventOutput, BehavioralOutput, DecisionOutput, PerceptionOutput, PredictionOutput, RealitySnapshot, RuntimeFeatureOutput
from observability.metrics import observe_pipeline_error, observe_pipeline_snapshot
from perception.engine import PerceptionEngine
from prediction.engine import PredictionEngine
from realtime.manager import ConnectionManager
from runtime_feature.engine import RuntimeFeatureEngine


class RealityOSPipeline:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.logger = logging.getLogger("realityos.pipeline")

        self.perception_engine = PerceptionEngine(settings)
        self.intelligence_engine = BehavioralIntelligenceEngine(target_count=settings.engagement_target_count)
        self.prediction_engine = PredictionEngine(forecast_horizon_seconds=120)
        self.decision_engine = DecisionEngine(settings)
        self.explainability_engine = ExplainabilityEngine()
        self.runtime_feature_engine = RuntimeFeatureEngine(settings)
        self.alert_notifier = AlertNotifier(settings)

        self.connection_manager = ConnectionManager()
        self._last_alert_emitted_at: datetime | None = None

        self.series = deque(maxlen=1200)
        self.latest_snapshot: RealitySnapshot | None = None
        self._snapshot_lock = asyncio.Lock()

        self._run_task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()

    async def start(self) -> None:
        self._stop_event.clear()
        self._run_task = asyncio.create_task(self._run(), name="realityos-pipeline")
        self.logger.info("Pipeline started")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._run_task:
            self._run_task.cancel()
            try:
                await self._run_task
            except asyncio.CancelledError:
                pass

        self.perception_engine.close()
        self.logger.info("Pipeline stopped")

    async def _run(self) -> None:
        while not self._stop_event.is_set():
            cycle_started = time.perf_counter()

            try:
                perception = await asyncio.to_thread(self.perception_engine.sample)
                behavior = self.intelligence_engine.update(perception)

                self.series.append(
                    {
                        "people_count": perception.people_count,
                        "motion_intensity": perception.motion_intensity,
                        "engagement_score": behavior.engagement_score,
                        "risk_index": behavior.risk_index,
                    }
                )

                prediction = self.prediction_engine.predict(self.series)
                decision = self.decision_engine.decide(perception, behavior, prediction)
                runtime_feature = self.runtime_feature_engine.predict(
                    people_count=perception.people_count,
                    density_level=perception.density_level,
                    engagement_score=behavior.engagement_score,
                    engagement_drop=behavior.engagement_drop,
                    predicted_people_2m=prediction.predicted_people,
                    risk_probability=prediction.risk_probability,
                    series=self.series,
                )
                explanation = self.explainability_engine.explain(perception, behavior, prediction, decision)

                snapshot = RealitySnapshot(
                    perception=PerceptionOutput(
                        timestamp=perception.timestamp,
                        people_count=perception.people_count,
                        density_level=perception.density_level,
                        motion_intensity=perception.motion_intensity,
                    ),
                    behavior=BehavioralOutput(
                        engagement_score=behavior.engagement_score,
                        crowd_stability_score=behavior.crowd_stability_score,
                        risk_index=behavior.risk_index,
                        engagement_drop=behavior.engagement_drop,
                        abnormal_spike=behavior.abnormal_spike,
                    ),
                    prediction=PredictionOutput(
                        predicted_people=prediction.predicted_people,
                        predicted_engagement=prediction.predicted_engagement,
                        risk_probability=prediction.risk_probability,
                    ),
                    decision=DecisionOutput(
                        decision=decision.decision,
                        confidence=decision.confidence,
                        alert=decision.alert,
                    ),
                    runtime_feature=RuntimeFeatureOutput(
                        system_type=runtime_feature.system_type,
                        trend_direction=runtime_feature.trend_direction,
                        predicted_people_5m=runtime_feature.predicted_people_5m,
                        predicted_risk_5m=runtime_feature.predicted_risk_5m,
                        confidence=runtime_feature.confidence,
                        rationale=runtime_feature.rationale,
                    ),
                    explanation=explanation,
                )

                async with self._snapshot_lock:
                    self.latest_snapshot = snapshot

                await self._persist_snapshot(snapshot)
                await self._record_alert_if_needed(snapshot)
                await self.connection_manager.broadcast(snapshot.model_dump(mode="json"))
                observe_pipeline_snapshot(snapshot)
            except Exception as exc:  # pragma: no cover - runtime variability
                observe_pipeline_error()
                self.logger.exception("Pipeline loop failed: %s", exc)

            elapsed = time.perf_counter() - cycle_started
            await asyncio.sleep(max(0.0, self.settings.sample_interval_seconds - elapsed))

    async def _persist_snapshot(self, snapshot: RealitySnapshot) -> None:
        async with SessionLocal() as session:
            session.add(
                TelemetryRecord(
                    timestamp=snapshot.perception.timestamp,
                    people_count=snapshot.perception.people_count,
                    density_level=snapshot.perception.density_level,
                    motion_intensity=snapshot.perception.motion_intensity,
                    engagement_score=snapshot.behavior.engagement_score,
                    crowd_stability_score=snapshot.behavior.crowd_stability_score,
                    risk_index=snapshot.behavior.risk_index,
                    engagement_drop=snapshot.behavior.engagement_drop,
                    abnormal_spike=snapshot.behavior.abnormal_spike,
                    predicted_people=snapshot.prediction.predicted_people,
                    predicted_engagement=snapshot.prediction.predicted_engagement,
                    risk_probability=snapshot.prediction.risk_probability,
                    decision=snapshot.decision.decision,
                    decision_confidence=snapshot.decision.confidence,
                    alert=snapshot.decision.alert,
                    explanation=snapshot.explanation,
                )
            )
            await session.commit()

    async def _record_alert_if_needed(self, snapshot: RealitySnapshot) -> None:
        if not snapshot.decision.alert:
            return

        timestamp = snapshot.perception.timestamp
        if self._last_alert_emitted_at is not None:
            elapsed = (timestamp - self._last_alert_emitted_at).total_seconds()
            if elapsed < self.settings.alert_cooldown_seconds:
                return

        webhook_sent, webhook_status = await self.alert_notifier.notify(snapshot)
        async with SessionLocal() as session:
            session.add(
                AlertEvent(
                    timestamp=snapshot.perception.timestamp,
                    people_count=snapshot.perception.people_count,
                    density_level=snapshot.perception.density_level,
                    risk_probability=snapshot.prediction.risk_probability,
                    decision=snapshot.decision.decision,
                    explanation=snapshot.explanation,
                    webhook_sent=webhook_sent,
                    webhook_status=webhook_status,
                )
            )
            await session.commit()

        self._last_alert_emitted_at = timestamp

    async def get_latest_snapshot(self) -> RealitySnapshot | None:
        async with self._snapshot_lock:
            return self.latest_snapshot

    async def get_latest_runtime_feature(self) -> RuntimeFeatureOutput | None:
        async with self._snapshot_lock:
            if self.latest_snapshot is None:
                return None
            return self.latest_snapshot.runtime_feature

    async def get_history(self, limit: int = 120) -> list[RealitySnapshot]:
        async with SessionLocal() as session:
            query = select(TelemetryRecord).order_by(desc(TelemetryRecord.timestamp)).limit(limit)
            result = await session.execute(query)
            rows = result.scalars().all()

        rows = list(reversed(rows))
        snapshots: list[RealitySnapshot] = []

        for row in rows:
            snapshots.append(
                RealitySnapshot(
                    perception=PerceptionOutput(
                        timestamp=row.timestamp,
                        people_count=row.people_count,
                        density_level=row.density_level,
                        motion_intensity=row.motion_intensity,
                    ),
                    behavior=BehavioralOutput(
                        engagement_score=row.engagement_score,
                        crowd_stability_score=row.crowd_stability_score,
                        risk_index=row.risk_index,
                        engagement_drop=row.engagement_drop,
                        abnormal_spike=row.abnormal_spike,
                    ),
                    prediction=PredictionOutput(
                        predicted_people=row.predicted_people,
                        predicted_engagement=row.predicted_engagement,
                        risk_probability=row.risk_probability,
                    ),
                    decision=DecisionOutput(
                        decision=row.decision,
                        confidence=row.decision_confidence,
                        alert=row.alert,
                    ),
                    explanation=row.explanation,
                )
            )

        return snapshots

    async def get_alert_events(self, limit: int = 50) -> list[AlertEventOutput]:
        async with SessionLocal() as session:
            query = select(AlertEvent).order_by(desc(AlertEvent.timestamp)).limit(limit)
            result = await session.execute(query)
            rows = result.scalars().all()

        output: list[AlertEventOutput] = []
        for row in rows:
            output.append(
                AlertEventOutput(
                    id=row.id,
                    timestamp=row.timestamp,
                    people_count=row.people_count,
                    density_level=row.density_level,
                    risk_probability=row.risk_probability,
                    decision=row.decision,
                    explanation=row.explanation,
                    webhook_sent=row.webhook_sent,
                    webhook_status=row.webhook_status,
                )
            )
        return output

    async def export_history_csv(self, limit: int = 2000) -> str:
        async with SessionLocal() as session:
            query = select(TelemetryRecord).order_by(desc(TelemetryRecord.timestamp)).limit(limit)
            result = await session.execute(query)
            rows = list(reversed(result.scalars().all()))

        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "timestamp",
                "people_count",
                "density_level",
                "motion_intensity",
                "engagement_score",
                "crowd_stability_score",
                "risk_index",
                "engagement_drop",
                "abnormal_spike",
                "predicted_people",
                "predicted_engagement",
                "risk_probability",
                "decision_confidence",
                "decision",
                "alert",
                "explanation",
            ]
        )

        for row in rows:
            writer.writerow(
                [
                    row.timestamp.isoformat(),
                    row.people_count,
                    row.density_level,
                    row.motion_intensity,
                    row.engagement_score,
                    row.crowd_stability_score,
                    row.risk_index,
                    row.engagement_drop,
                    row.abnormal_spike,
                    row.predicted_people,
                    row.predicted_engagement,
                    row.risk_probability,
                    row.decision_confidence,
                    row.decision,
                    row.alert,
                    row.explanation,
                ]
            )

        return buffer.getvalue()

    def get_runtime_mode(self) -> str:
        return self.perception_engine.runtime_mode

    def get_perception_mode_state(self) -> dict[str, str | bool]:
        return self.perception_engine.mode_state()

    def set_perception_mode(self, mode: str) -> dict[str, str | bool]:
        return self.perception_engine.set_requested_mode(mode)

    def get_latest_frame_jpeg(self) -> bytes | None:
        return self.perception_engine.get_latest_frame_jpeg()

