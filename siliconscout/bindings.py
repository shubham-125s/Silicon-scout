"""Read the hardware rule files (Documentation/devicetree/bindings) and work out which supplies a block needs.

The rules can depend on the chip ("if compatible contains X then required Y"), so they are worked out for the
block's full compatible list.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import yaml

VOLTS = re.compile(r"(?:(\d+(?:\.\d+)?)\s*(?:-|to|or|and|/)\s*)?(\d+(?:\.\d+)?)\s*(m?)V\b")
Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # the C version is much faster


@dataclass
class SupplyRule:
    required: bool = False
    description: str = ""
    sources: set[str] = field(default_factory=set)
    is_pattern: bool = False  # the name is a regular expression that covers several supplies

    @property
    def microvolts(self) -> list[int]:
        """Voltages written in the description. Most rule files do not state any."""
        found = {round(float(number) * (1_000 if milli else 1_000_000))
                 for *numbers, milli in VOLTS.findall(self.description) for number in numbers if number}
        return sorted(found)


class Bindings:
    def __init__(self, folder: Path):
        self.folder = folder
        self.schemas: dict[str, dict] = {}
        self.by_compatible: dict[str, list[str]] = {}
        for path in sorted(folder.rglob("*.yaml")):
            name = path.relative_to(folder).as_posix()
            schema = yaml.load(path.read_text(encoding="utf-8"), Loader)
            self.schemas[name] = schema
            for compatible in set(_strings((schema.get("properties") or {}).get("compatible"))):
                self.by_compatible.setdefault(compatible, []).append(name)

    def rules(self, compatibles: tuple[str, ...]) -> dict[str, SupplyRule]:
        """Supply name (without "-supply") to its rule, using the first compatible that has a rule file."""
        files = next((self.by_compatible[c] for c in compatibles if c in self.by_compatible), [])
        rules: dict[str, SupplyRule] = {}
        forbidden: set[str] = set()
        seen: set[str] = set()
        for name in files:
            self._file(name, compatibles, rules, forbidden, seen)
        return {name: rule for name, rule in rules.items() if name not in forbidden}

    def _file(self, name: str, compatibles, rules, forbidden, seen) -> None:
        if name in self.schemas and name not in seen:
            seen.add(name)
            self._apply(self.schemas[name], name, compatibles, rules, forbidden, seen)

    def _apply(self, schema: dict, file: str, compatibles, rules, forbidden, seen) -> None:
        def rule(key: str) -> SupplyRule:
            found = rules.setdefault(key.replace("-supply", ""), SupplyRule())
            found.sources.add(file)
            return found

        for key, spec in (schema.get("properties") or {}).items():
            if key.endswith("-supply"):
                if spec is False:
                    forbidden.add(key.removesuffix("-supply"))
                else:
                    found = rule(key)
                    if isinstance(spec, dict) and spec.get("description"):
                        found.description = " ".join(spec["description"].split())
        for key, spec in (schema.get("patternProperties") or {}).items():
            if "-supply" in key and spec is not False:
                rule(key).is_pattern = True
        for key in schema.get("required") or []:
            if key.endswith("-supply"):
                rule(key).required = True

        # shortcut: "anyOf/oneOf: required ..." (need one of several supplies) is not read, add it if a rule needs it
        for part in schema.get("allOf") or []:
            self._apply(part, file, compatibles, rules, forbidden, seen)
        if "if" in schema:
            branch = {True: "then", False: "else", None: ""}[holds(schema["if"], compatibles)]
            self._apply(schema.get(branch) or {}, file, compatibles, rules, forbidden, seen)
        target, _, inside = schema.get("$ref", "").partition("#")
        if target and not inside:
            base = "" if target.startswith("/schemas/") else file.rpartition("/")[0]
            self._file(_join(base, target.removeprefix("/schemas/")), compatibles, rules, forbidden, seen)


def holds(condition: dict, compatibles: tuple[str, ...]) -> bool | None:
    """Is this "if" true for a block with these compatibles? None means it depends on something else."""
    results: list[bool | None] = []
    for key, value in condition.items():
        if key == "not":
            inner = holds(value, compatibles)
            results.append(None if inner is None else not inner)
        elif key == "allOf":
            results.append(_all([holds(v, compatibles) for v in value]))
        elif key in ("anyOf", "oneOf"):
            options = [holds(v, compatibles) for v in value]
            results.append(True if True in options else None if None in options else False)
        elif key == "required":
            results.append(True if value == ["compatible"] else None)
        elif key == "properties":
            results += [_matches(spec, compatibles) if name == "compatible" else None for name, spec in value.items()]
        else:
            results.append(None)
    return _all(results)


def _matches(spec: dict, compatibles: tuple[str, ...]) -> bool | None:
    test, combine = (spec["contains"], any) if "contains" in spec else (spec, all)
    if "enum" in test:
        return combine(c in test["enum"] for c in compatibles)
    if "const" in test:
        return combine(c == test["const"] for c in compatibles)
    if "pattern" in test:
        return combine(bool(re.search(test["pattern"], c)) for c in compatibles)
    return None


def _all(results: list[bool | None]) -> bool | None:
    return False if False in results else None if None in results else True


def _strings(spec) -> Iterator[str]:
    """Every compatible named by a `compatible:` entry, however deeply it is nested."""
    if isinstance(spec, dict):
        for key, value in spec.items():
            if key == "const":
                yield value
            elif key == "enum":
                yield from value
            elif key in ("items", "oneOf", "anyOf", "allOf", "contains"):
                yield from _strings(value)
    elif isinstance(spec, list):
        for item in spec:
            yield from _strings(item)


def _join(folder: str, target: str) -> str:
    """Resolve "../x.yaml" against the folder of the file that mentions it."""
    parts: list[str] = []
    for part in f"{folder}/{target}".split("/"):
        if part == "..":
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts)
