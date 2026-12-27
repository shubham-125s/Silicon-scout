"""OpenTelemetry records of a run, saved as JSON lines. The live page reads the same file.

Set OTEL_EXPORTER_OTLP_ENDPOINT to send them to an OpenTelemetry collector as well.
"""

import json
import os
from pathlib import Path
from threading import Lock

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Tracer


class JsonLines(SpanProcessor):
    """Writes one line when a step starts and one when it ends, so that a running step is visible."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.lock = path, Lock()

    def _write(self, event: str, span, time: int, **more) -> None:
        row = {"event": event, "id": f"{span.context.span_id:016x}", "trace": f"{span.context.trace_id:032x}",
               "parent": f"{span.parent.span_id:016x}" if span.parent else None, "name": span.name,
               "time": time / 1e9, "attributes": dict(span.attributes or {}), **more}
        with self.lock, self.path.open("a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(row) + "\n")

    def on_start(self, span, parent_context=None) -> None:
        self._write("start", span, span.start_time)

    def on_end(self, span) -> None:
        error = "" if span.status.is_ok or span.status.is_unset else span.status.description or "failed"
        self._write("end", span, span.end_time, seconds=(span.end_time - span.start_time) / 1e9, error=error)


def open_log(path: Path) -> Tracer:
    provider = TracerProvider(resource=Resource.create({"service.name": "siliconscout"}))
    provider.add_span_processor(JsonLines(path))
    if os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter  # only if it is used

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    return provider.get_tracer("siliconscout")


def read_log(path: Path) -> list[dict]:
    """All complete lines. The last one may still be half written."""
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows
