import json
from pathlib import Path

import pytest

from siliconscout.swap_rule import COMMENT, find_swapped

GOLDEN = Path(__file__).parent.parent / "golden"
CASES = [json.loads(line) for line in (GOLDEN / "cases.jsonl").read_text(encoding="utf-8").splitlines()]
SWAPPED = [c for c in CASES if c["mistake"] == "swapped_supplies"]


def read(case: dict, version: str) -> str:
    return (GOLDEN / "files" / case["id"] / f"{version}_{case['file']}").read_text(encoding="utf-8")


def scan(case: dict, version: str) -> list:
    return find_swapped({case["file"]: COMMENT.sub("", read(case, version))})


def test_there_are_twenty_unique_cases():
    assert len(CASES) == 20
    assert len({c["commit"] for c in CASES}) == 20


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_case_matches_its_files(case):
    before, after = read(case, "before"), read(case, "after")
    assert before != after
    assert case["maintainer_reason"]
    assert all(line in before for line in case["removed"])
    assert all(line in after for line in case["added"])


@pytest.mark.parametrize("case", SWAPPED, ids=lambda c: c["id"])
def test_rule_flags_the_mistake_and_passes_the_fix(case):
    assert scan(case, "before")
    assert not scan(case, "after")
