"""Rebuild the golden set from a Linux kernel clone: python scripts/build_golden.py <linux-dir>"""

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DTS = "arch/arm64/boot/dts/qcom/"

# commit, file, mistake type, evidence needed to spot it, role
CASES = [
    ("c0ea3b63398", "qcs8550-aim300.dtsi", "swapped_supplies", "ontology", "teach"),
    ("b426fedcef8", None, "swapped_supplies", "ontology", "test"),
    ("9d883d21fc1", None, "swapped_supplies", "ontology", "test"),
    ("a3b3a060b69", None, "swapped_supplies", "ontology", "test"),
    ("6b1195eeb20", None, "swapped_supplies", "ontology", "test"),
    ("3b50c16faa8", None, "swapped_supplies", "ontology", "test"),
    ("de7bc562fc3", None, "incomplete_supplies", "binding", "teach"),
    ("e55080f068f", None, "incomplete_supplies", "binding", "test"),
    ("0d567fb7def", None, "incomplete_supplies", "binding", "test"),
    ("30f593fa008", None, "wrong_rail", "outside_document", "teach"),
    ("f03dd49f884", None, "wrong_rail", "similar_board", "test"),
    ("5ce920e6a8d", None, "wrong_voltage", "outside_document", "teach"),
    ("efdbeae860b", None, "wrong_voltage", "similar_board", "test"),
    ("663f5e10dd2", None, "wrong_voltage", "ontology", "test"),
    ("bf48271e14a", None, "wrong_voltage", "outside_document", "test"),
    ("1dd7d9d41de", None, "wrong_voltage", "ontology", "test"),
    ("dbf62a117a1", None, "missing_supply", "binding", "teach"),
    ("b3938d24080", None, "missing_supply", "binding", "test"),
    ("c303e89f7f1", None, "missing_supply", "outside_document", "test"),
    ("a44338975cf", None, "missing_supply", "binding", "test"),
]
TRAILER = re.compile(r"^(\w+(-\w+)*-by|Link|Cc|Closes|Fixes|Tested|Change-Id):", re.IGNORECASE)


def main(linux: str) -> None:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", linux, *args], check=True, capture_output=True, encoding="utf-8"
        ).stdout

    cases = []
    for number, (commit, name, mistake, evidence, role) in enumerate(CASES, 1):
        full, date, subject = git("log", "-1", "--format=%H|%ad|%s", "--date=short", commit).strip().split("|", 2)
        if name is None:
            changed = git("show", "--format=", "--name-only", commit).split()
            assert len(changed) == 1, (commit, changed)
            name = changed[0].removeprefix(DTS)
        body = git("log", "-1", "--format=%b", commit)
        reason = " ".join(x for x in body.splitlines() if x and not TRAILER.match(x))
        diff = git("show", "--format=", "-U0", commit, "--", DTS + name).splitlines()
        case_id = f"case{number:02d}"
        folder = ROOT / "golden/files" / case_id
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"before_{name}").write_text(git("show", f"{commit}^:{DTS}{name}"), encoding="utf-8")
        (folder / f"after_{name}").write_text(git("show", f"{commit}:{DTS}{name}"), encoding="utf-8")
        cases.append({
            "id": case_id, "role": role, "file": name, "mistake": mistake,
            "evidence_needed": evidence, "commit": full, "date": date, "subject": subject,
            "removed": [x[1:].strip() for x in diff if x.startswith("-") and not x.startswith("---") and x[1:].strip()],
            "added": [x[1:].strip() for x in diff if x.startswith("+") and not x.startswith("+++") and x[1:].strip()],
            "maintainer_reason": reason, "human_checked": False,
        })
    (ROOT / "golden/cases.jsonl").write_text("".join(json.dumps(c) + "\n" for c in cases), encoding="utf-8")
    with (ROOT / "golden/review.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        out = csv.writer(handle)
        out.writerow(["id", "role", "file", "mistake (check)", "evidence needed (check)", "old lines", "correct lines",
                      "maintainer's reason", "kernel commit", "OK? (yes/no)", "your notes"])
        for c in cases:
            out.writerow([c["id"], c["role"], c["file"], c["mistake"], c["evidence_needed"], "\n".join(c["removed"]),
                          "\n".join(c["added"]), c["maintainer_reason"],
                          f"https://git.kernel.org/torvalds/c/{c['commit'][:12]}", "", ""])
    print(f"wrote {len(cases)} cases")


if __name__ == "__main__":
    main(sys.argv[1])
