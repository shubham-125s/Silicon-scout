import asyncio
import json
import time

import pytest
from starlette.testclient import TestClient

from siliconscout import live
from siliconscout.telemetry import open_log

ME = {"X-SiliconScout": "1"}
PLACES = [{"source": "arch/arm64/boot/dts/qcom/wrong.dts:9", "text": "the second port"}]


@pytest.fixture
def page(tmp_path):
    """The page with a run that writes one step, waits for the decision and saves it."""
    async def work(folder, place, scout, decision):
        with open_log(folder / "trace.jsonl").start_as_current_span("run", attributes={"place": place, "scout": scout}):
            answer = await decision
        (folder / "run.json").write_text(json.dumps({"outcome": "done", "answer": answer}))
    with TestClient(live.create_app(work, lambda: PLACES, tmp_path), base_url="http://127.0.0.1") as client:
        yield client


def start(page, **more):
    return page.post("/api/runs", json={"place": PLACES[0]["source"], "scout": True, **more}, headers=ME)


def until(check):
    for _ in range(100):
        if check():
            return True
        time.sleep(0.02)
    return False


def test_a_run_starts_shows_its_steps_and_takes_a_decision(page):
    name = start(page).json()["id"]
    assert until(lambda: page.get(f"/api/runs/{name}").json()["events"])
    first = page.get(f"/api/runs/{name}").json()
    assert first["events"][0]["attributes"]["scout"] is True and first["running"]
    assert page.get(f"/api/runs/{name}?after=1").json()["events"] == []
    assert page.post(f"/api/runs/{name}/decision", json={"approve": True, "approved": "abc"}, headers=ME).status_code == 200
    assert until(lambda: not page.get(f"/api/runs/{name}").json()["running"])
    assert page.get(f"/api/runs/{name}").json()["run"]["answer"] == {"approve": True, "approved": "abc"}
    assert [run["id"] for run in page.get("/api/runs").json()] == [name]


def test_another_website_cannot_start_or_approve(page):
    assert page.post("/api/runs", json={"place": PLACES[0]["source"], "scout": True}).status_code == 403
    name = start(page).json()["id"]
    assert page.post(f"/api/runs/{name}/decision", json={"approve": True, "approved": "x"}).status_code == 403
    assert page.get("/api/runs", headers={"Host": "evil.example"}).status_code == 400
    page.post(f"/api/runs/{name}/decision", json={"approve": False, "approved": ""}, headers=ME)


def test_only_known_places_and_one_run_at_a_time(page):
    assert start(page, place="arch/arm64/boot/dts/qcom/other.dts:1").status_code == 400
    name = start(page).json()["id"]
    assert start(page).status_code == 409
    page.post(f"/api/runs/{name}/decision", json={"approve": False, "approved": ""}, headers=ME)


def test_a_run_name_cannot_leave_the_folder(page):
    assert page.get("/api/runs/..%2F..%2Fsecret").status_code == 404
    assert page.get("/api/runs/unknown").status_code == 404


def test_a_run_that_breaks_says_so(tmp_path):
    async def broken(folder, place, scout, decision):
        await asyncio.sleep(0)
        raise RuntimeError("Gemini is busy")
    with TestClient(live.create_app(broken, lambda: PLACES, tmp_path), base_url="http://127.0.0.1") as page:
        name = start(page).json()["id"]
        assert until(lambda: page.get(f"/api/runs/{name}").json()["error"])
        assert "Gemini is busy" in page.get(f"/api/runs/{name}").json()["error"]
        assert start(page).status_code == 200  # the page can go on


def test_the_page_is_served(page):
    assert "SiliconScout" in page.get("/").text
