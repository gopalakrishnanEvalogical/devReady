"""Two declared version requirements for one tool that nothing can satisfy at once.

Example: `.nvmrc` says 20 while `package.json` engines says >=22. Only fixed source labels
(file names) are ever reported, never a value read from a project file.
"""

from __future__ import annotations

import re
from pathlib import Path

from devready.checks.project import _engines, _read
from devready.models import Result, Status
from devready.versions import Version, parse_version, satisfies

_PLAIN = re.compile(r"v?\d+(?:\.\d+){0,2}")
_NUMBERS = re.compile(r"\d+(?:\.\d+){0,2}")
HIGH = 999


def _pad(parts: tuple[int, ...], fill: int) -> Version:
    return (*parts, *([fill] * (3 - len(parts))))[:3]


def _candidates(pin: tuple[int, ...], spec: str) -> list[Version]:
    """Versions the pin allows that are worth testing: its bounds and the spec's own numbers."""
    found = [_pad(pin, 0), _pad(pin, HIGH)]
    for raw in _NUMBERS.findall(spec):
        n = _pad(tuple(int(p) for p in raw.split(".")), 0)
        if n[: len(pin)] != pin:
            continue
        found += [n, (n[0], n[1], n[2] + 1), (n[0], n[1] + 1, 0)]
    return [v for v in found if v[: len(pin)] == pin]


def _conflict(a: str, b: str) -> bool:
    """True only when both are understood and cannot be satisfied together."""
    plain_a, plain_b = bool(_PLAIN.fullmatch(a)), bool(_PLAIN.fullmatch(b))
    if plain_a and plain_b:
        pa, pb = parse_version(a), parse_version(b)
        return bool(pa and pb and pa[0] != pb[0])  # majors only: minors often differ on purpose
    if plain_a == plain_b:
        return False  # two ranges: not decided here
    pin, spec = (a, b) if plain_a else (b, a)
    parsed = parse_version(pin)
    if parsed is None or satisfies((0, 0, 0), spec) is None:
        return False
    results = [satisfies(v, spec) for v in _candidates(parsed, spec)]
    return all(r is False for r in results)


def _join(labels: list[str]) -> str:
    return (
        " and ".join(labels) if len(labels) == 2 else f"{', '.join(labels[:-1])} and {labels[-1]}"
    )


def check_pin_conflict(
    sources: list[tuple[str, str]], cid: str, title: str, docs: str = ""
) -> list[Result]:
    """`sources` is [(fixed label, declared value)]. One WARN naming the clashing labels."""
    clashing: list[str] = []
    for i, (la, va) in enumerate(sources):
        for lb, vb in sources[i + 1 :]:
            if _conflict(va, vb):
                for label in (la, lb):
                    if label not in clashing:
                        clashing.append(label)
    if not clashing:
        return []
    clashing.sort(key=[label for label, _ in sources].index)
    verb = "both" if len(clashing) == 2 else "all"
    return [
        Result(
            cid,
            title,
            Status.WARN,
            f"{_join(clashing)} cannot {verb} be met",
            "Make the declared versions agree, or remove the ones you do not need.",
            docs,
        )
    ]


def node_sources(root: Path) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for name in (".nvmrc", ".node-version"):
        if (text := _read(root / name)) is not None:
            out.append((name, text.strip()))
            break
    if (text := _read(root / "package.json")) is not None:
        try:
            spec = _engines(text)
        except (ValueError, AttributeError):
            spec = None
        if spec:
            out.append(("package.json engines", spec.strip()))
    if (text := _read(root / ".tool-versions")) is not None:
        for line in text.splitlines():
            parts = line.split("#")[0].split()
            if len(parts) >= 2 and parts[0] in ("nodejs", "node"):
                out.append((".tool-versions", parts[1]))
                break
    return out


def check_node_pin_conflict(root: Path) -> list[Result]:
    return check_pin_conflict(
        node_sources(root),
        "project.node.pin_conflict",
        "Node pins",
        "https://nodejs.org/en/download",
    )
