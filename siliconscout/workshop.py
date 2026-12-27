"""Second MCP server: evidence from files and history, and a safe copy in which one board file can be changed.

Linux itself is only read. All changes go into the folder of the run, and no tool can send anything anywhere.
"""

import difflib
import json
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import urllib.parse
import urllib.request
from collections import Counter
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from rdflib import Graph

from siliconscout import server
from siliconscout.bindings import VOLTS
from siliconscout.dts import Board, read_board
from siliconscout.ontology import BINDINGS, DTS, GOLDEN, LIMITS, _add_board, _supplies
from siliconscout.swap_rule import included, load, voltage

ROOT = Path(__file__).parent.parent
LINUX = Path(os.environ.get("SILICONSCOUT_LINUX", ROOT.parent / "linux"))
RUN = Path(os.environ.get("SILICONSCOUT_RUN", ROOT / "build" / "runs" / "manual"))
KERNEL = ROOT / "build" / "kernel"  # the kernel's compiler and patch checker, see scripts/get_kernel_tools.sh
GITHUB = "https://api.github.com/repos/torvalds/linux/"
MAX_TEXT = 9000

mcp = MCPServer("siliconscout-workshop")


def _board_file(name: str) -> Path:
    path = LINUX / DTS / name
    if Path(name).name != name or not path.is_file():
        raise ToolError(f"There is no board file {name}. Give the plain file name, such as board.dts.")
    return path


@mcp.tool()
def read_lines(file: str, first: int, last: int) -> dict[str, Any]:
    """Read lines of a board or chip file in Linux, at most 80. file is the plain name, such as board.dts."""
    lines = _board_file(file).read_text(encoding="utf-8").splitlines()
    wanted = range(max(first, 1), min(last, first + 79, len(lines)) + 1)
    return {"lines": [{"source": f"{DTS}/{file}:{n}", "text": lines[n - 1]} for n in wanted]}


@mcp.tool()
def read_binding(compatible: str) -> dict[str, Any]:
    """Read the hardware rule file (binding) of a block type, found by its compatible text."""
    line = re.compile(rf"""^\s*(-|-?\s*const:)\s*['"]?{re.escape(compatible)}['"]?\s*$""", re.MULTILINE)
    for path in sorted((LINUX / BINDINGS).rglob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        if compatible in text and line.search(text.partition("\nexamples:")[0]):
            return {"source": path.relative_to(LINUX).as_posix(), "text": text[:MAX_TEXT], "cut": len(text) > MAX_TEXT}
    raise ToolError(f"No binding lists {compatible}.")


def ask_github(path: str) -> Any:
    """Read public Linux history. Answers are kept, because GitHub allows 60 questions an hour without an account."""
    kept = ROOT / "build" / "github" / (re.sub(r"\W+", "_", path) + ".json")
    if not kept.exists():
        request = urllib.request.Request(GITHUB + path, headers={"User-Agent": "siliconscout"})
        with urllib.request.urlopen(request, timeout=30) as reply:
            text = reply.read()
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(text)
    return json.loads(kept.read_text(encoding="utf-8"))


@cache
def answers_of_test_cases() -> set[str]:
    rows = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines()]
    return {row["commit"] for row in rows if row["role"] == "test"}


def _is_answer(sha: str) -> bool:
    return any(answer.startswith(sha) or sha.startswith(answer) for answer in answers_of_test_cases())


def _history(file: str) -> tuple[list[dict], int]:
    found = ask_github("commits?per_page=40&path=" + urllib.parse.quote(f"{DTS}/{file}"))
    shown = [commit for commit in found if not _is_answer(commit["sha"])]
    return shown, len(found) - len(shown)


@mcp.tool()
def file_history(file: str) -> dict[str, Any]:
    """The last 40 Linux changes (commits) of a board file, newest first. Read one with show_commit."""
    _board_file(file)
    shown, hidden = _history(file)
    return {"commits": [{"source": f"commit {commit['sha'][:12]}", "date": commit["commit"]["committer"]["date"][:10],
                         "subject": commit["commit"]["message"].splitlines()[0]} for commit in shown], "hidden": hidden}


@mcp.tool()
def show_commit(commit: str, file: str, near: str = "") -> dict[str, Any]:
    """The message of one Linux change and what it changed in one board file. commit is the short number.

    A change can be long. Give near, such as the label of the block, to see only the lines around that text.
    """
    sha = commit.removeprefix("commit ").strip()
    if not re.fullmatch(r"[0-9a-f]{12,40}", sha):
        raise ToolError("Give a commit number of at least 12 digits, as listed by file_history.")
    if _is_answer(sha):
        raise ToolError("This commit is hidden, because it is the answer of a test case.")
    found = ask_github(f"commits/{sha}")
    diff = next((f.get("patch", "") for f in found.get("files", []) if f["filename"] == f"{DTS}/{file}"), "")
    if near and diff:
        rows = diff.splitlines()
        hits = [n for n, row in enumerate(rows) if near in row]
        close = sorted({m for n in hits for m in range(max(n - 3, 0), min(n + 9, len(rows)))})
        diff = "\n".join(rows[n] for n in close) or f"The change of {file} does not contain {near}."
    if len(diff) > 5000:
        diff = diff[:5000] + "\n(The rest is cut. Call again with near.)"
    return {"source": f"commit {sha[:12]}", "date": found["commit"]["committer"]["date"][:10],
            "message": found["commit"]["message"][:4000], "changed_files": len(found.get("files", [])),
            "change": diff or f"This commit does not change {file}."}


def _copy() -> Path:
    """The safe copy of all board files. It is made on the first edit."""
    folder = RUN / "dts"
    if not folder.exists():
        RUN.mkdir(parents=True, exist_ok=True)
        shutil.copytree(LINUX / DTS, folder)
    return folder


def _diff(file: str) -> str:
    old, new = ((folder / file).read_text(encoding="utf-8").splitlines(keepends=True) for folder in (LINUX / DTS, _copy()))
    return "".join(difflib.unified_diff(old, new, f"a/{DTS}/{file}", f"b/{DTS}/{file}"))


@mcp.tool()
def edit_copy(file: str, old: str, new: str) -> dict[str, str]:
    """Replace one piece of text in the safe copy of a board file. Linux itself does not change.

    old must be the exact text, with its tabs, and must occur once. Every call starts again from the original file, so
    make the whole fix in one call.
    """
    text = _board_file(file).read_text(encoding="utf-8")
    if text.count(old) != 1 or not old:
        raise ToolError(f"The old text is in {text.count(old) if old else 0} places. It must be in exactly 1. "
                        "Add the lines around it, with tabs as in the file.")
    (_copy() / file).write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    return {"diff": _diff(file)}


def _values(board: Board) -> dict[tuple[str, str], str]:
    return {(node.path, name): prop.value for node in board.root.walk() for name, prop in node.props.items()}


def _flags(rule: str, name: str, board: Board, source: str) -> bool:
    """Whether the rule flags this part of the board. shortcut: the graph holds this board only, no rule compares boards."""
    graph = Graph()
    graph.bind("ss", server.SS)
    _add_board(graph, name, board, NoBindings(), Counter())
    return source in {row.get("source") for row in server.select(rule, "source", graph)}


class NoBindings:
    def rules(self, compatibles) -> dict:
        return {}


def _tool(name: str) -> str | None:
    beside_git = Path(shutil.which("git") or "").parent.parent / "usr" / "bin" / f"{name}.exe"
    return shutil.which(name) or (str(beside_git) if beside_git.exists() else None)


def _compile(folder: Path, name: str) -> tuple[bool, Counter]:
    """Compile a board as the kernel build does. Returns whether it worked, and its messages without line numbers."""
    dtc = next(iter((KERNEL / "scripts" / "dtc").glob("dtc.exe")), KERNEL / "scripts" / "dtc" / "dtc")
    with tempfile.TemporaryDirectory() as temporary:
        plain = Path(temporary) / "board.dts"
        first = subprocess.run([_tool("cpp"), "-nostdinc", "-undef", "-D__DTS__", "-x", "assembler-with-cpp",
                                "-I", folder, "-I", KERNEL / "include", "-o", plain, folder / name],
                               capture_output=True, text=True, timeout=120, check=False)
        if first.returncode:
            return False, Counter(first.stderr.splitlines())
        second = subprocess.run([dtc, "-@", "-O", "dtb", "-b", "0", "-o", Path(temporary) / "board.dtb", plain],
                                capture_output=True, text=True, timeout=120, check=False)
    words = [re.sub(r"^.*?(Warning|ERROR|Error)", r"\1", line) for line in second.stderr.splitlines()
             if re.search(r"Warning|ERROR|Error", line)]
    return second.returncode == 0, Counter(words)


def _mail(file: str, subject: str, body: str) -> str:
    """The text that `git am` can read. A person adds their name and signature."""
    date = datetime.now(UTC).strftime("%a, %d %b %Y %H:%M:%S +0000")
    changed = _diff(file)
    return f"Date: {date}\nSubject: [PATCH] {subject}\n\n{body.strip()}\n---\n{changed}-- \nSiliconScout\n"


@mcp.tool()
def run_checks(source: str, rule: str, subject: str, body: str, fixes: str = "") -> dict[str, Any]:
    """Check the change in the safe copy and its message, and build the patch. Nothing here asks an LLM."""
    file, _, line = source.rpartition("/")[2].partition(":")
    copy, original = _copy(), LINUX / DTS
    commits = {commit["sha"][:12]: commit["commit"]["message"].splitlines()[0] for commit in _history(file)[0]}
    blamed = fixes.removeprefix("commit ").strip()[:12]
    body = "\n\n".join(textwrap.fill(part, 72, break_long_words=False) for part in re.split(r"\n\s*\n", body.strip()))
    if blamed:
        body += f'\n\nFixes: {blamed} ("{commits.get(blamed, "unknown")}")'
    if not _diff(file):
        raise ToolError("Nothing was changed yet.")
    texts = load(original)
    name = next(n for n in sorted(texts) if n.endswith(".dts") and file in included(texts, n))
    before, after = read_board(original / name), read_board(copy / name)
    here = f"{file}:{line}"
    node = next(n for n in before.root.walk() if any(p.source == here for p in n.props.values()))
    results = []

    def add(title: str, good: bool | None, detail: str) -> None:
        results.append({"name": title, "result": {True: "pass", False: "fail", None: "not run"}[good], "detail": detail})

    old, new = _values(before), _values(after)
    changed = sorted(key for key in old.keys() | new.keys() if old.get(key) != new.get(key))
    wrong = [f"{path} {prop}" for path, prop in changed if path != node.path or not prop.endswith("-supply")]
    add("Nothing else changed", bool(changed) and not wrong,
        f"Outside the flagged supplies: {', '.join(wrong)}" if wrong else
        "; ".join(f"{prop}: {old.get((path, prop))} to {new.get((path, prop))}" for path, prop in changed)
        or "No setting of the board changed.")

    prop = next(name for name, p in node.props.items() if p.source == here)
    fixed = next((n for n in after.root.walk() if n.path == node.path), None)
    now = fixed.props.get(prop) if fixed else None
    was = _flags(rule, Path(name).stem, before, source)
    still = now is not None and _flags(rule, Path(name).stem, after, f"{DTS}/{now.source}")
    add("The mistake is gone", now is not None and not still if was else None,
        "The rule no longer flags this place." if was and not still else
        "The rule still flags this place." if was else "The rule does not flag the original place, so this says nothing.")

    ready = (KERNEL / "scripts" / "dtc").exists() and _tool("cpp")
    if ready:
        _, warnings = _compile(original, name)
        worked, more = _compile(copy, name)
        added = list((more - warnings).elements())
        add("Linux's compiler accepts it", worked and not added,
            "; ".join(added)[:1500] or f"dtc compiled {name}, with no new warning.")
    else:
        add("Linux's compiler accepts it", None, "The kernel's compiler is not built here.")

    patch = _mail(file, subject, body)
    with tempfile.TemporaryDirectory() as temporary:
        target = Path(temporary) / DTS / file
        target.parent.mkdir(parents=True)
        target.write_text((original / file).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        saved = Path(temporary) / "fix.patch"
        saved.write_text(patch, encoding="utf-8", newline="\n")
        applied = subprocess.run(["git", "apply", "--check", saved], cwd=temporary, capture_output=True, text=True, check=False)
        add("The patch applies to Linux", applied.returncode == 0, applied.stderr.strip() or "git apply --check found no problem.")
        script, perl = KERNEL / "scripts" / "checkpatch.pl", _tool("perl")
        if script.exists() and perl:
            styled = subprocess.run([perl, script, "--no-tree", "--no-summary", "--terse", "--show-types", "--ignore",
                                     "UNKNOWN_COMMIT_ID,MISSING_SIGN_OFF", saved], capture_output=True, text=True, check=False)
            problems = [text.partition(": ")[2] for text in styled.stdout.splitlines() if re.search("ERROR|WARNING|CHECK", text)]
            add("Linux's patch checker accepts it", not problems, "; ".join(problems)[:1500] or
                "checkpatch.pl found no problem. The missing signature is left out on purpose.")
        else:
            add("Linux's patch checker accepts it", None, "checkpatch.pl or perl is missing.")

    used = [regulator for board, part in ((before, node), (after, fixed)) if part
            for regulator in _supplies(part, board).values() if regulator]
    real = {int(regulator.props[limit].value.strip("<>"), 0) for regulator in used for limit in LIMITS if limit in regulator.props}
    real |= {volts for regulator in used for label in regulator.labels if (volts := voltage(label, {}))}  # vreg_l3f_0p88
    message = f"{subject}\n{body}"
    written = [(number, float(number) * (1e3 if match[3] else 1e6), (1e3 if match[3] else 1e6))
               for match in VOLTS.finditer(message) for number in (match[1], match[2]) if number]
    unreal = [number for number, volts, unit in written
              if not any(abs(round(limit / unit, len(number.partition(".")[2])) - volts / unit) < 1e-9 for limit in real)]
    add("Voltages in the message are real", not unreal,
        f"Not a limit of these regulators: {', '.join(unreal)}. Real limits in volts: {sorted(v / 1e6 for v in real)}"
        if unreal else "Every voltage in the message is a limit of the regulators used here.")

    cited = set(re.findall(r"\b[0-9a-f]{12,40}\b", message))
    unknown = sorted(sha for sha in cited if sha[:12] not in commits)
    add("Commits in the message exist", not unknown, f"Not in the history of {file}: {', '.join(unknown)}" if unknown else
        f"{len(cited)} cited, all in the history of {file}.")

    if blamed in commits:
        text = (original / file).read_text(encoding="utf-8").splitlines()[int(line) - 1].strip()
        change = show_commit(blamed, file, text)["change"]
        added = [row[1:].strip() for row in change.splitlines() if row.startswith("+")]
        add("Fixes names the change that caused it", text in added, f"That change {'added' if text in added else 'did not add'}: {text}")
    else:
        add("Fixes names the change that caused it", False if commits else None,
            "Set fixes to the change that added the wrong lines." if commits else f"No history of {file} to check it with.")

    signed = re.findall(r"^\s*(?:Signed-off-by|Reviewed-by|Acked-by|Tested-by|Reported-by).*$", body, re.MULTILINE | re.IGNORECASE)
    add("Left for a person to sign", not signed, "Agents must not add: " + "; ".join(signed) if signed else
        "No signature or review was made up.")
    return {"checks": results, "patch": patch}


@mcp.tool()
def save_patch(patch: str) -> dict[str, str]:
    """Save the patch that a person approved in the folder of this run. Nothing is sent."""
    RUN.mkdir(parents=True, exist_ok=True)
    (RUN / "approved.patch").write_text(patch, encoding="utf-8", newline="\n")
    return {"saved": str(RUN / "approved.patch")}


if __name__ == "__main__":
    mcp.run()
