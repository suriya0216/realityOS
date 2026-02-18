from __future__ import annotations

import asyncio
import logging
import random
import smtplib
from email.message import EmailMessage

try:
    import httpx
except Exception:  # pragma: no cover - optional runtime dependency
    httpx = None

from config import Settings
from models.schemas import RealitySnapshot
from observability.metrics import observe_alert_emit


class AlertNotifier:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.logger = logging.getLogger("realityos.alerts")
        self._jitter_rng = random.Random(7)

    async def notify(self, snapshot: RealitySnapshot) -> tuple[bool, str]:
        self.logger.warning(
            "ALERT | risk=%.2f | people=%s | density=%s | decision=%s",
            snapshot.prediction.risk_probability,
            snapshot.perception.people_count,
            snapshot.perception.density_level,
            snapshot.decision.decision,
        )

        observe_alert_emit("log", "sent")
        payload = self._build_payload(snapshot)
        message = self._build_message(snapshot)
        channel_status: dict[str, str] = {}

        channel_status["webhook"] = await self._notify_webhook(payload)
        channel_status["slack"] = await self._notify_slack(message)
        channel_status["sms"] = await self._notify_sms(message, payload)
        channel_status["email"] = await self._notify_email(snapshot, message)

        sent_any = any(status == "sent" for status in channel_status.values())
        status_summary = ";".join(f"{channel}:{status}" for channel, status in channel_status.items())
        return sent_any, status_summary

    async def _notify_webhook(self, payload: dict) -> str:
        if not self.settings.alert_webhook_url:
            observe_alert_emit("webhook", "not-configured")
            return "not-configured"
        status = await self._send_json_payload("webhook", self.settings.alert_webhook_url, payload)
        observe_alert_emit("webhook", status)
        return status

    async def _notify_slack(self, message: str) -> str:
        if not self.settings.alert_slack_webhook_url:
            observe_alert_emit("slack", "not-configured")
            return "not-configured"
        status = await self._send_json_payload("slack", self.settings.alert_slack_webhook_url, {"text": message})
        observe_alert_emit("slack", status)
        return status

    async def _notify_sms(self, message: str, payload: dict) -> str:
        if not self.settings.alert_sms_webhook_url:
            observe_alert_emit("sms", "not-configured")
            return "not-configured"
        sms_payload = {"message": message, "payload": payload}
        status = await self._send_json_payload("sms", self.settings.alert_sms_webhook_url, sms_payload)
        observe_alert_emit("sms", status)
        return status

    async def _notify_email(self, snapshot: RealitySnapshot, message: str) -> str:
        if not self.settings.smtp_host or not self.settings.alert_email_from or not self.settings.alert_email_to:
            observe_alert_emit("email", "not-configured")
            return "not-configured"

        subject = (
            f"[RealityOS Alert] Risk {int(round(snapshot.prediction.risk_probability * 100))}% | "
            f"People {snapshot.perception.people_count}"
        )

        attempts = max(1, self.settings.alert_retry_attempts)
        final_status = "error"

        for attempt in range(1, attempts + 1):
            try:
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, self._send_email_sync, subject, message)
                observe_alert_emit("email", "sent")
                return "sent"
            except Exception as exc:  # pragma: no cover - smtp runtime variability
                final_status = "error"
                self.logger.exception("Email alert send failed attempt=%s/%s: %s", attempt, attempts, exc)
                if attempt < attempts:
                    await asyncio.sleep(self._retry_delay(attempt))

        observe_alert_emit("email", final_status)
        return final_status

    async def _send_json_payload(self, channel: str, url: str, payload: dict) -> str:
        if httpx is None:
            self.logger.warning("%s notifier configured but httpx is unavailable", channel)
            return "httpx-missing"

        attempts = max(1, self.settings.alert_retry_attempts)
        timeout = max(1.0, self.settings.alert_http_timeout_seconds)
        final_status = "error"

        for attempt in range(1, attempts + 1):
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.post(url, json=payload)

                if response.status_code < 300:
                    return "sent"

                final_status = f"http-{response.status_code}"
                self.logger.warning(
                    "%s notifier failed status=%s attempt=%s/%s",
                    channel,
                    response.status_code,
                    attempt,
                    attempts,
                )
                if not self._is_retryable_http_status(response.status_code):
                    break
            except Exception as exc:  # pragma: no cover - network variability
                final_status = "error"
                self.logger.exception("%s notifier send failed attempt=%s/%s: %s", channel, attempt, attempts, exc)

            if attempt < attempts:
                await asyncio.sleep(self._retry_delay(attempt))

        return final_status

    def _build_payload(self, snapshot: RealitySnapshot) -> dict:
        return {
            "timestamp": snapshot.perception.timestamp.isoformat(),
            "risk_probability": snapshot.prediction.risk_probability,
            "people_count": snapshot.perception.people_count,
            "density_level": snapshot.perception.density_level,
            "decision": snapshot.decision.decision,
            "explanation": snapshot.explanation,
        }

    def _build_message(self, snapshot: RealitySnapshot) -> str:
        risk_percent = int(round(snapshot.prediction.risk_probability * 100))
        return (
            f"RealityOS alert: risk={risk_percent}% | people={snapshot.perception.people_count} | "
            f"density={snapshot.perception.density_level}. Decision: {snapshot.decision.decision}"
        )

    def _send_email_sync(self, subject: str, message: str) -> None:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.settings.alert_email_from
        msg["To"] = ", ".join(self.settings.alert_email_to)
        msg.set_content(message)

        with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=12) as smtp:
            if self.settings.smtp_use_tls:
                smtp.starttls()

            if self.settings.smtp_username:
                smtp.login(self.settings.smtp_username, self.settings.smtp_password or "")

            smtp.send_message(msg)

    def _retry_delay(self, attempt: int) -> float:
        base = max(0.1, self.settings.alert_retry_backoff_seconds)
        max_backoff = max(base, self.settings.alert_retry_max_backoff_seconds)
        jitter = max(0.0, self.settings.alert_retry_jitter_seconds)
        exponential = min(max_backoff, base * (2 ** (attempt - 1)))
        return exponential + self._jitter_rng.uniform(0.0, jitter)

    def _is_retryable_http_status(self, status_code: int) -> bool:
        return status_code == 429 or status_code >= 500
