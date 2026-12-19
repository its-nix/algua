"""The judge's mailbox and files: what a submission must hold to be judged, and writes that never
leave half a line or a file others could read while it is written. Research can write the mailbox,
so nothing in it may stop the judge."""

import hashlib
import json
import math
import os
from collections.abc import Container
from pathlib import Path
from typing import Any

from algua.funnel import forward
from algua.markets.specs import TRADED


def check_evidence(evidence: Any) -> None:
    """Refuse evidence the judge could not score."""
    if not isinstance(evidence, dict) or set(evidence) != {"params", "markets", "research"}:
        raise ValueError("evidence needs exactly params, markets and research")
    params, markets, research = (evidence[k] for k in ("params", "markets", "research"))
    if not isinstance(params, dict) or not all(
            isinstance(k, str) and type(v) is int for k, v in params.items()):
        raise ValueError("params must map names to whole numbers")
    if not isinstance(markets, list | tuple) or not markets or not all(
            isinstance(m, str) and m in TRADED for m in markets) or len(set(markets)) < len(
            markets):
        raise ValueError(f"markets must be among {list(TRADED)}, each once")
    if not isinstance(research, list | tuple) or len(research) != 3 or not all(
            type(x) in (int, float) and math.isfinite(x) for x in research) or (
            research[0] < 2 or research[0] != int(research[0]) or research[2] <= 0):
        raise ValueError("research must be sessions (2 or more), sum and sum of squares of daily R")


def names(path: Path) -> set[str]:
    """The idea and the code hash a mailbox file holds; empty when the file cannot be read."""
    try:
        doc = json.loads(path.read_text())
        return {x for x in (doc.get("id"), doc.get("sha")) if isinstance(x, str)}
    except Exception:  # noqa: BLE001 - whatever is wrong with it, it names nothing
        return set()


def read(inbox: Path, takes: Container[str]) -> tuple[list[dict[str, Any]], int]:
    """The submissions to a judge in ``takes``, and how many files could not be read. A bad file
    is left where it is and spends no exam; submissions to an older judge are not this one's."""
    docs, unreadable = [], 0
    for path in sorted(inbox.glob("*.json")):
        try:
            if not path.is_file():  # a pipe would keep the judge waiting
                raise ValueError("not a file")
            doc = json.loads(path.read_text())
            if doc.get("judge") not in takes:
                continue
            texts = [doc.get(k) for k in ("id", "sha", "source", "submitted_at")]
            if not all(isinstance(x, str) for x in texts):
                raise ValueError("incomplete submission")
            if doc["sha"] != hashlib.sha256(doc["source"].encode()).hexdigest():
                raise ValueError("altered submission")
            check_evidence(doc.get("exam"))
            if "forward" in doc:
                forward.check(doc["forward"])
        except Exception:  # noqa: BLE001 - research can write here: no file may stop the judge
            unreadable += 1
            continue
        docs.append(doc)
    return docs, unreadable


def append(path: Path, line: str) -> None:
    """One write, on the disk before anything else happens: a kill leaves no half line."""
    fd = os.open(path, os.O_WRONLY | os.O_APPEND)
    try:
        os.write(fd, line.encode())
        os.fsync(fd)
    finally:
        os.close(fd)


def write(path: Path, text: str, mode: int) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    tmp.touch(mode=0o600)  # never readable by others while it is written
    tmp.write_text(text)
    tmp.chmod(mode)
    tmp.replace(path)
