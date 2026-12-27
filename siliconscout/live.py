"""The live page: start a run, watch every step and approve or reject the patch.

    python -m siliconscout.live

It shows the OpenTelemetry records of the run and nothing else. Only this computer can open it.
"""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from siliconscout.agents import SERVER
from siliconscout.evaluate_team import saved_rule
from siliconscout.ontology import DTS
from siliconscout.swap_rule import find_swapped, load
from siliconscout.team import RUNS, assemble, new_folder, team_model, workshop_server
from siliconscout.telemetry import read_log
from siliconscout.workshop import LINUX

PAGE = Path(__file__).with_name("live.html")
PORT = 8017
Work = Callable[[Path, str, bool, asyncio.Future], Awaitable[None]]


def create_app(work: Work, places: Callable[[], list[dict]], runs: Path, lifespan=None) -> Starlette:
    known = places()
    active: dict[str, tuple[asyncio.Task, asyncio.Future]] = {}
    errors: dict[str, str] = {}

    def refuse(status: int, why: str) -> JSONResponse:
        return JSONResponse({"error": why}, status)

    def folder_of(name: str) -> Path | None:
        return runs / name if re.fullmatch(r"[\w-]+", name) and (runs / name).is_dir() else None

    def running(name: str) -> bool:
        return name in active and not active[name][0].done()

    async def page(_: Request):
        return FileResponse(PAGE)

    async def list_places(_: Request):
        return JSONResponse(known)

    async def list_runs(_: Request):
        found = []
        for folder in sorted((f for f in runs.iterdir() if f.is_dir()) if runs.exists() else [], reverse=True):
            saved = folder / "run.json"
            outcome = json.loads(saved.read_text(encoding="utf-8")).get("outcome") if saved.exists() else ""
            found.append({"id": folder.name, "outcome": outcome, "running": running(folder.name)})
        return JSONResponse(found)

    async def show_run(request: Request):
        name = request.path_params["name"]
        folder = folder_of(name)
        if folder is None:
            return refuse(404, "No such run.")
        saved = folder / "run.json"
        return JSONResponse({"events": read_log(folder / "trace.jsonl")[int(request.query_params.get("after", 0)):],
                             "run": json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else None,
                             "running": running(name), "error": errors.get(name, "")})

    async def start(request: Request):
        # Other websites cannot send this header to us without being asked first, and we never agree.
        if "x-siliconscout" not in request.headers:
            return refuse(403, "Only the page itself may start a run.")
        asked = await request.json()
        if asked["place"] not in {place["source"] for place in known}:
            return refuse(400, "Unknown place.")
        if any(running(name) for name in active):
            return refuse(409, "A run is still going on, or waits for a decision.")
        folder = new_folder(asked["place"].rpartition("/")[2].partition(":")[0], runs)
        folder.mkdir(parents=True)
        decision = asyncio.get_running_loop().create_future()

        async def go() -> None:
            try:
                await work(folder, asked["place"], bool(asked["scout"]), decision)
            except Exception as error:  # noqa: BLE001 the page shows it
                errors[folder.name] = deepest(error)
        active[folder.name] = asyncio.create_task(go()), decision
        return JSONResponse({"id": folder.name})

    async def decide(request: Request):
        name = request.path_params["name"]
        if "x-siliconscout" not in request.headers:
            return refuse(403, "Only the page itself may decide.")
        if not running(name) or active[name][1].done():
            return refuse(409, "This run does not wait for a decision.")
        answer = await request.json()
        active[name][1].set_result({"approve": answer["approve"] is True, "approved": str(answer["approved"])})
        return JSONResponse({"ok": True})

    return Starlette(lifespan=lifespan, middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])],
                     routes=[Route("/", page), Route("/api/places", list_places), Route("/api/runs", list_runs),
                             Route("/api/runs", start, methods=["POST"]), Route("/api/runs/{name}", show_run),
                             Route("/api/runs/{name}/decision", decide, methods=["POST"])])


def deepest(error: BaseException) -> str:
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return f"{type(error).__name__}: {error}"[:600]


def flagged_places() -> list[dict]:
    """The 17 places that the hand-written rule flags, and one correct place to see the team refuse."""
    found = []
    for finding in find_swapped(load(LINUX / DTS)):
        lines = (LINUX / DTS / finding.file).read_text(encoding="utf-8").splitlines()
        opening = next(n for n, line in enumerate(lines) if line.startswith(f"{finding.node} {{"))
        line = next(n for n in range(opening, len(lines)) if "vdda-phy-supply" in lines[n]) + 1
        found.append({"source": f"{DTS}/{finding.file}:{line}", "flagged": True,
                      "text": f"{finding.file.rpartition('.')[0]}  {finding.node[1:]}"})
    found.append({"source": f"{DTS}/lemans-evk.dts:1175", "flagged": False, "text": "lemans-evk  usb_0_qmpphy (this one is correct)"})
    return found


def main() -> None:
    reader: list[Client] = []

    @asynccontextmanager
    async def lifespan(app):
        async with Client(SERVER) as client:  # one server for all runs, because loading the graph takes a while
            reader.append(client)
            warm = asyncio.create_task(client.call_tool("query_ontology", {"sparql": "SELECT ?s WHERE { ?s a ss:Chip }"}))
            yield
            warm.cancel()

    async def work(folder: Path, place: str, scout: bool, decision: asyncio.Future) -> None:
        model, name = team_model()
        async with Client(workshop_server(folder)) as maker:
            crew = await assemble(model, name, [reader[0], maker], folder, InMemorySaver())
            state = await crew.start("case01", place.rpartition("/")[2].partition(":")[0],
                                     place, "" if scout else saved_rule())
            if state["outcome"] == "waiting for a person":
                await crew.decide(**await decision)

    print(f"Open http://127.0.0.1:{PORT}")
    uvicorn.run(create_app(work, flagged_places, RUNS, lifespan), host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
