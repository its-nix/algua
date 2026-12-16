"""How far a batch is, and when an unattended one must stop and wait for a person."""

from typing import Any

BROKEN = "machine:"  # how the reason of an idea put aside after crashes starts
FAULTS = 3  # crashes at one idea before it is put aside, and ideas put aside before a run refuses
BARREN = 6  # ideas in a row without a card before a run refuses: the models, not the ideas, fail


def broken(idea: dict[str, Any]) -> bool:
    return (idea["stopped"] or "").startswith(BROKEN)


def refuse(ideas: list[dict[str, Any]]) -> None:
    """Stop an unattended batch that something other than its ideas keeps failing."""
    if sum(broken(i) for i in ideas) >= FAULTS:
        raise RuntimeError(f"{FAULTS} ideas crashed the machine: find out why before going on")
    last = ideas[-BARREN:]
    if len(last) == BARREN and all(i["step"] == "done" and "card" not in i for i in last):
        raise RuntimeError(f"the last {BARREN} ideas got no card: look at the models' answers")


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
