import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from siliconscout.telemetry import open_log, read_log


def test_a_log_shows_a_step_when_it_starts_and_when_it_ends(tmp_path):
    path = tmp_path / "trace.jsonl"
    tracer = open_log(path)
    with tracer.start_as_current_span("outer", attributes={"a": 1}):
        with tracer.start_as_current_span("inner") as inner:
            inner.set_attribute("b", "two")
        assert [(e["event"], e["name"]) for e in read_log(path)] == [
            ("start", "outer"), ("start", "inner"), ("end", "inner")]
    outer, inner, inner_end, outer_end = read_log(path)
    assert inner["parent"] == outer["id"] and outer["parent"] is None
    assert outer["attributes"] == {"a": 1} and inner_end["attributes"] == {"b": "two"}
    assert outer_end["time"] >= outer["time"]


def test_a_failed_step_keeps_its_error(tmp_path):
    path = tmp_path / "trace.jsonl"
    try:
        with open_log(path).start_as_current_span("step"):
            raise ValueError("no")
    except ValueError:
        pass
    assert "ValueError" in read_log(path)[-1]["error"]


def test_a_missing_or_half_written_log_can_be_read(tmp_path):
    path = tmp_path / "trace.jsonl"
    assert read_log(path) == []
    path.write_text('{"event": "start"}\n{"event": "en')
    assert read_log(path) == [{"event": "start"}]


def test_records_also_go_to_a_collector_if_one_is_set(tmp_path, monkeypatch):
    got = []

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    collector = HTTPServer(("127.0.0.1", 0), Collector)
    Thread(target=collector.serve_forever, daemon=True).start()
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", f"http://127.0.0.1:{collector.server_port}")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_COMPRESSION", "none")
    monkeypatch.setenv("OTEL_BSP_SCHEDULE_DELAY", "50")
    with open_log(tmp_path / "trace.jsonl").start_as_current_span("execute_tool read_lines"):
        pass
    for _ in range(100):
        if got:
            break
        time.sleep(0.05)
    collector.shutdown()
    path, body = got[0]
    assert path == "/v1/traces" and b"execute_tool read_lines" in body and b"siliconscout" in body
