"""Step 1: twenty pitches from the writer, three of them picked by the critic."""

from typing import Any

from algua.funnel.ask import Ask, ask_json
from algua.funnel.themes import PICKED, THEMES, prompt

PITCHES, LEAST = 20, 10  # asked for; fewer than ``LEAST`` leave the critic no choice

LINK = "From this link"  # marks a link idea's pitch


def source(row: dict[str, str]) -> str:
    """Where a pitch in the sheet comes from. A link idea whose record was deleted is still one: it
    must reach the bar of 2019 to 2023, whatever the sheet says. An owner row whose ``from`` says
    ``blind`` is blind (``funnel.tag``); a blank or unknown one is the owner's, and tagged."""
    if f"[{LINK}: " in row["pitch"]:
        return "links"
    said = row.get("from", "").strip()
    return said if said in THEMES or said == "blind" else "owner"


def pick(writer: Ask, critic: Ask, theme: str, free: list[str], *, about: str, earlier: str,
         facts: dict[str, Any], lessons: str, tried: str) -> list[dict[str, Any]]:
    """``about`` is the theme's text, ``free`` the links it may use, ``earlier`` every pitch."""

    def twenty(x: Any) -> None:
        if len(x) < LEAST or not all(p["pitch"].strip() and p["who_pays"].strip() for p in x):
            raise ValueError(f"a list of {PITCHES} pitches, each with who_pays")
        if theme == "links" and not all(
                type(p["link"]) is int and 1 <= p["link"] <= len(free) for p in x):
            raise ValueError(f"each pitch needs its link, 1 to {len(free)}")

    found = ask_json(writer, prompt("pitch", theme=about, facts=facts, lessons=lessons,
                                    pitches=earlier), twenty)[:PITCHES]
    if theme == "links":
        for p in found:
            p["pitch"] += f" [{LINK}: {free[p['link'] - 1]}]"

    def three(x: Any) -> None:
        if len(x) != PICKED or not all(type(n) is int and 1 <= n <= len(found) for n in x):
            raise ValueError(f"{PICKED} different whole numbers from 1 to {len(found)}")
        if len({found[n - 1]["link"] if theme == "links" else n for n in x}) < PICKED:
            raise ValueError("pick three different pitches, each from another link")

    numbered = "\n".join(f"{n}. {p['pitch']} (Who pays: {p['who_pays']})"
                         for n, p in enumerate(found, 1))
    return [found[n - 1] for n in ask_json(
        critic, prompt("pick", pitches=numbered, earlier=earlier, tried=tried), three)]
