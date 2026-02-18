import logging

from observability.tracing import get_trace_id


def _install_trace_log_record_factory() -> None:
    current_factory = logging.getLogRecordFactory()
    if getattr(current_factory, "_realityos_trace_factory", False):
        return

    def trace_record_factory(*args, **kwargs):  # type: ignore[no-untyped-def]
        record = current_factory(*args, **kwargs)
        record.trace_id = get_trace_id()
        return record

    trace_record_factory._realityos_trace_factory = True  # type: ignore[attr-defined]
    logging.setLogRecordFactory(trace_record_factory)


def setup_logging(level: str) -> None:
    _install_trace_log_record_factory()
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | trace=%(trace_id)s | %(message)s",
        force=True,
    )

