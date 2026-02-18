from __future__ import annotations

from typing import TYPE_CHECKING

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

if TYPE_CHECKING:
    from models.schemas import RealitySnapshot

HTTP_REQUESTS_TOTAL = Counter(
    "realityos_http_requests_total",
    "Total HTTP requests handled by RealityOS API.",
    ["method", "path", "status"],
)

HTTP_REQUEST_LATENCY_SECONDS = Histogram(
    "realityos_http_request_latency_seconds",
    "HTTP request latency in seconds.",
    ["method", "path"],
    buckets=(0.002, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)

PIPELINE_CYCLES_TOTAL = Counter(
    "realityos_pipeline_cycles_total",
    "Total RealityOS pipeline loop executions.",
)

PIPELINE_ERRORS_TOTAL = Counter(
    "realityos_pipeline_errors_total",
    "Total pipeline loop failures.",
)

LIVE_PEOPLE_COUNT = Gauge(
    "realityos_live_people_count",
    "Latest observed people count.",
)

LIVE_ENGAGEMENT_SCORE = Gauge(
    "realityos_live_engagement_score",
    "Latest engagement score.",
)

LIVE_RISK_PROBABILITY = Gauge(
    "realityos_live_risk_probability",
    "Latest predicted risk probability.",
)

ALERT_EVENTS_TOTAL = Counter(
    "realityos_alert_events_total",
    "Alert emission attempts by channel and status.",
    ["channel", "status"],
)

AUTH_FAILURES_TOTAL = Counter(
    "realityos_auth_failures_total",
    "Authentication failures by reason.",
    ["reason"],
)

RATE_LIMIT_BLOCKS_TOTAL = Counter(
    "realityos_rate_limit_blocks_total",
    "Rate-limit blocked requests by path.",
    ["path"],
)

TOKEN_REVOCATIONS_TOTAL = Counter(
    "realityos_token_revocations_total",
    "Token revocation events by result.",
    ["result"],
)

TOKEN_REVOKED_REJECTIONS_TOTAL = Counter(
    "realityos_token_revoked_rejections_total",
    "Requests rejected due to revoked tokens.",
)


def observe_http_request(method: str, path: str, status_code: int, duration_seconds: float) -> None:
    status = str(status_code)
    HTTP_REQUESTS_TOTAL.labels(method=method, path=path, status=status).inc()
    HTTP_REQUEST_LATENCY_SECONDS.labels(method=method, path=path).observe(max(duration_seconds, 0.0))


def observe_pipeline_snapshot(snapshot: RealitySnapshot) -> None:
    PIPELINE_CYCLES_TOTAL.inc()
    LIVE_PEOPLE_COUNT.set(snapshot.perception.people_count)
    LIVE_ENGAGEMENT_SCORE.set(snapshot.behavior.engagement_score)
    LIVE_RISK_PROBABILITY.set(snapshot.prediction.risk_probability)


def observe_pipeline_error() -> None:
    PIPELINE_ERRORS_TOTAL.inc()


def observe_alert_emit(channel: str, status: str) -> None:
    ALERT_EVENTS_TOTAL.labels(channel=channel, status=status).inc()


def observe_auth_failure(reason: str) -> None:
    AUTH_FAILURES_TOTAL.labels(reason=reason).inc()


def observe_rate_limit_block(path: str) -> None:
    RATE_LIMIT_BLOCKS_TOTAL.labels(path=path).inc()


def observe_token_revocation(result: str) -> None:
    TOKEN_REVOCATIONS_TOTAL.labels(result=result).inc()


def observe_token_revoked_rejection() -> None:
    TOKEN_REVOKED_REJECTIONS_TOTAL.inc()


def metrics_payload() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
