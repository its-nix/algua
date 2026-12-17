"""How far a batch is, and when an unattended one must stop and wait for a person."""

import json
from pathlib import Path
from typing import Any

from algua.funnel.card import CASE
from algua.primitives.atomic_io import write_text_atomic

BROKEN = "machine:"  # how the reason of an idea put aside after crashes starts
FAULTS = 3  # crashes at one idea before it is put aside, and ideas put aside before a run refuses
BARREN = 6  # ideas in a row without a card, or batches of pitches in a row that cannot be used,
# before a run refuses: the models, not the ideas, fail
PITCHES = "unusable_pitches"  # in the work folder: how many batches in a row; kept between runs


def broken(idea: dict[str, Any]) -> bool:
    return (idea["stopped"] or "").startswith(BROKEN)


def unusable(home: Path) -> int:
    path = home / PITCHES
    return int(path.read_text()) if path.exists() else 0


def note_pitches(home: Path, usable: bool) -> None:
    write_text_atomic(str(0 if usable else unusable(home) + 1), home / PITCHES)


def refuse(ideas: list[dict[str, Any]], home: Path) -> None:
    """Stop an unattended batch that something other than its ideas keeps failing."""
    if sum(broken(i) for i in ideas) >= FAULTS:
        raise RuntimeError(f"{FAULTS} ideas crashed the machine: find out why before going on")
    last = ideas[-BARREN:]
    if len(last) == BARREN and all(i["step"] == "done" and "card" not in i for i in last):
        raise RuntimeError(f"the last {BARREN} ideas got no card: look at the models' answers")
    if unusable(home) >= BARREN:
        raise RuntimeError(f"{BARREN} batches of pitches in a row could not be used: look at the "
                           f"models' answers, then delete {PITCHES} in the work folder")


def count_cards(ideas: list[dict[str, Any]]) -> int:
    """Ideas that used up a card; one that only crashed the machine did not."""
    return sum("card" in i and not broken(i) for i in ideas)


def summary(ideas: list[dict[str, Any]]) -> dict[str, Any]:
    ended: dict[str, int] = {}
    for i in ideas:
        at = i["stopped"].split(":")[0] if i["stopped"] else i["step"]
        ended[at] = ended.get(at, 0) + 1
    return {"ideas": len(ideas), "cards": count_cards(ideas), "ended_at": ended,
            "to_review": [i["card"]["name"] for i in ideas if i["step"] == "review"]}


def reopen(home: Path) -> list[str]:
    """Send every idea that the case's arithmetic stopped on to the attack, once: that arithmetic
    rests on the writer's own guesses (owner decision, 2026-12-17). What stopped it stays on record
    under ``guess``; the attack, the tests and the screen are the same as for any idea."""
    ids = []
    for path in sorted((home / "ideas").glob("f*.json")):
        idea = json.loads(path.read_text())
        if idea["step"] == "done" and (idea["stopped"] or "").startswith(CASE):
            idea |= {"guess": {"stopped": idea["stopped"], "lesson": idea["lesson"]},
                     "step": "attack", "stopped": None, "lesson": ""}
            write_text_atomic(json.dumps(idea, indent=1), path)
            ids.append(idea["id"])
    return ids
