"""Environment variables a project's .npmrc references, e.g. `_authToken=${NPM_TOKEN}`.

Only variable NAMES are collected and only `name in environ` is tested: a value is never read,
kept or reported. Nothing but a validated name is ever echoed.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path

from devready.checks.project import _read
from devready.models import Result, Status

MAX_NAMES = 20
SHOWN = 10
_REF = re.compile(r"\$\{([A-Z_][A-Z0-9_]{0,39})\}")  # plain ${NAME} only, no ${NAME-default}


def _names(text: str) -> list[str]:
    found: list[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith((";", "#")):
            continue
        for name in _REF.findall(line):
            if name not in found:
                found.append(name)
    return found[:MAX_NAMES]


def check_npmrc(root: Path, environ: Mapping[str, str] = os.environ) -> list[Result]:
    text = _read(root / ".npmrc")
    names = _names(text) if text is not None else []
    if not names:
        return []
    cid, title = "project.node.npmrc", ".npmrc variables"
    missing = [n for n in names if n not in environ]  # presence only, never the value
    if not missing:
        return [
            Result(
                cid,
                title,
                Status.PASS,
                f"all {len(names)} referenced variables are set",
                file=".npmrc",
            )
        ]
    return [
        Result(
            cid,
            title,
            Status.FAIL,
            f"{len(missing)} of {len(names)} referenced variables not set: "
            f"{', '.join(missing[:SHOWN])}",
            "Set these variables in your shell or CI (values are never read).",
            "https://docs.npmjs.com/cli/configuring-npm/npmrc#auth-related-configuration",
            ".npmrc",
        )
    ]
