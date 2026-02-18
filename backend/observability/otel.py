from __future__ import annotations

import logging

from config import Settings

logger = logging.getLogger("realityos.otel")
_instrumentation_enabled = False


def setup_opentelemetry(app, settings: Settings) -> None:  # type: ignore[no-untyped-def]
    global _instrumentation_enabled
    if _instrumentation_enabled:
        return

    if not settings.otel_enabled:
        logger.info("OpenTelemetry disabled")
        return

    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
    except Exception as exc:  # pragma: no cover - optional deps
        logger.warning("OpenTelemetry dependencies unavailable: %s", exc)
        return

    headers = _parse_otel_headers(settings.otel_exporter_headers)
    resource = Resource.create(
        {
            "service.name": settings.otel_service_name,
            "deployment.environment": settings.environment,
        }
    )
    sampler = ParentBased(TraceIdRatioBased(settings.otel_sampling_ratio))
    provider = TracerProvider(resource=resource, sampler=sampler)
    exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint, headers=headers)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(app, excluded_urls="/health,/metrics")
    HTTPXClientInstrumentor().instrument()
    _instrumentation_enabled = True
    logger.info(
        "OpenTelemetry enabled | endpoint=%s | service=%s | sample_ratio=%s",
        settings.otel_exporter_otlp_endpoint,
        settings.otel_service_name,
        settings.otel_sampling_ratio,
    )


def _parse_otel_headers(raw_headers: str | None) -> dict[str, str] | None:
    if not raw_headers:
        return None

    result: dict[str, str] = {}
    for pair in raw_headers.split(","):
        if "=" not in pair:
            continue
        key, value = pair.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key and value:
            result[key] = value
    return result or None
