"""Read one board the way the kernel's device tree compiler does, but remember where each value came from.

A board (.dts) includes chip files (.dtsi). Later lines override earlier ones, and nodes or properties can be deleted.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

TOKEN = re.compile(
    r"(?P<skip>/\*.*?\*/|//[^\n]*|\s+)"
    r"|(?P<directive>#[ \t]*(?:include|define|undef|ifdef|ifndef|if|else|elif|endif)\b[^\n]*)"
    r'|(?P<word>"(?:\\.|[^"\\])*"|&\{[^}]*\}|[{};]|(?:(?!/[/*])[^\s{};"])+)',
    re.DOTALL,
)


@dataclass
class Property:
    value: str
    source: str  # file:line


@dataclass(eq=False)
class Node:
    name: str
    parent: "Node | None"
    source: str
    labels: list[str] = field(default_factory=list)
    props: dict[str, Property] = field(default_factory=dict)
    children: dict[str, "Node"] = field(default_factory=dict)

    @property
    def path(self) -> str:
        return "/" if self.parent is None else f"{self.parent.path.rstrip('/')}/{self.name}"

    @property
    def enabled(self) -> bool:
        status = self.props.get("status")
        return (status is None or status.value in ('"okay"', '"ok"')) and (self.parent is None or self.parent.enabled)

    def walk(self) -> Iterator["Node"]:
        yield self
        for child in self.children.values():
            yield from child.walk()


@dataclass
class Board:
    root: Node
    labels: dict[str, Node] = field(default_factory=dict)
    files: set[str] = field(default_factory=set)
    problems: list[str] = field(default_factory=list)


def read_board(path: Path) -> Board:
    board = Board(Node("/", None, f"{path.name}:1"))
    stack: list[Node] = []
    words: list[str] = []
    start = ""
    defines: dict[str, str] = {}
    for word, source in _words(path, board, defines):
        if word == "{":
            stack.append(_open(board, stack, " ".join(words), start, defines))
        elif word == "}":
            stack.pop()
        elif word == ";":
            if stack or words[:1] == ["/delete-node/"]:
                _statement(board, stack[-1] if stack else board.root, words, start)
        else:
            if not words:
                start = source
            words.append(word)
            continue
        words = []
    if stack:
        board.problems.append(f"{path.name}: a node is never closed")
    return board


def _words(path: Path, board: Board, defines: dict[str, str]) -> Iterator[tuple[str, str]]:
    """Yield each word with its file:line, following includes and #if blocks."""
    board.files.add(path.name)
    text = path.read_text(encoding="utf-8")
    line = 1
    active = [True]  # one entry per open #if
    for match in TOKEN.finditer(text):
        source = f"{path.name}:{line}"
        line += match[0].count("\n")
        if match["word"] and all(active):
            yield match["word"], source
        if not match["directive"]:
            continue
        name, _, rest = match[0][1:].strip().partition(" ")
        args = re.sub(r"/\*.*|//.*", "", rest).split() if name != "include" else [rest]
        if name in ("ifdef", "ifndef"):
            active.append((args[0] in defines) == (name == "ifdef"))
        elif name == "if":
            active.append(args != ["0"])  # shortcut: only "#if 0" is understood, extend if Linux uses more
        elif name == "else":
            active[-1] = not active[-1]
        elif name == "endif":
            active.pop()
        elif not all(active):
            continue
        elif name == "define":
            defines[args[0]] = " ".join(args[1:])
        elif name == "undef":
            defines.pop(args[0], None)
        elif name == "include":
            target = re.search(r'["<]([^">]+)[">]', rest)[1]
            if (path.parent / target).is_file():
                yield from _words(path.parent / target, board, defines)
            elif not target.startswith("dt-bindings/"):  # those files only hold constants
                board.problems.append(f"{source}: missing include {target}")


def _open(board: Board, stack: list[Node], header: str, source: str, defines: dict[str, str]) -> Node:
    """Find or create the node that a `label: name {` line opens."""
    labels = re.findall(r"(\w+)\s*:", header)
    name = re.split(r"[\s:]+", header)[-1]
    if name == "/":
        node = board.root
    elif name.startswith("&"):
        node = _find(board, name)
        if node is None:
            board.problems.append(f"{source}: unknown label {name}")
            node = Node(name, None, source)  # not attached, so its content is dropped
    else:
        base, at, address = name.partition("@")
        name = base + at + defines.get(address, address)
        parent = stack[-1]
        node = parent.children.setdefault(name, Node(name, parent, source))
    for label in labels:
        board.labels[label] = node
        if label not in node.labels:
            node.labels.append(label)
    return node


def _find(board: Board, reference: str) -> Node | None:
    """Look up `&label` or `&{/path/to/node}`."""
    if not reference.startswith("&{"):
        return board.labels.get(reference[1:])
    node = board.root
    for name in filter(None, reference[2:-1].split("/")):
        node = node and node.children.get(name)
    return node


def _statement(board: Board, node: Node, words: list[str], source: str) -> None:
    if not words:
        return
    if words[0] == "/delete-property/":
        node.props.pop(words[1], None)
    elif words[0] == "/delete-node/":
        target = _find(board, words[1]) if words[1].startswith("&") else node.children.get(words[1])
        if target is not None and target.parent is not None:
            target.parent.children.pop(target.name, None)
            board.labels = {label: n for n in board.root.walk() for label in n.labels}
    else:
        name, _, value = " ".join(words).partition("=")
        node.props[name.strip()] = Property(value.strip(), source)
