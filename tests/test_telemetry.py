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
