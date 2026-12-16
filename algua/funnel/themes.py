"""Where a batch of pitches looks (spec, "Where ideas come from"): five themes in equal shares."""

import json
from collections.abc import Callable, Container, Iterable, Sequence
from pathlib import Path
from string import Template
from typing import Any

from algua.funnel.ask import BadAnswer

PROMPTS = Path(__file__).with_name("prompts")
PICKED = 3  # ideas taken from each batch of pitches
THEMES = {
    "links": "", "reading": "",  # their text is made when they are used
    "forced": "Who is forced to trade? Think of hedgers, index and fund rules, margin calls, "
              "deliveries, auctions, options dealers, central banks, tax and month-end dates, and "
              "people whose working hours end.",
    "failures": "Our own failures. Read the lessons below: what would make the opposite trade "
                "work, or the same cause at another hour, in another market, or on a larger move?",
    "other_fields": "Other fields. Take a mechanism from biology, traffic, insurance, epidemics, "
                    "queues, sport, weather or engineering, and find it in these markets.",
}


def prompt(name: str, **values: Any) -> str:
    """A question with its values in it; ``$desk`` is what every idea can know and do."""
    text = {k: v if isinstance(v, str) else json.dumps(v, indent=1) for k, v in values.items()}
    text["desk"] = (PROMPTS / "desk.md").read_text().strip()
    return Template((PROMPTS / f"{name}.md").read_text()).substitute(text)


class Themes:
    """``links``: what the link search found. ``reading``: the next paper or transcript, or None."""

    def __init__(self, links: Iterable[str] = (),
                 reading: Callable[[], str | None] = lambda: None) -> None:
        self.links, self.reading = list(links), reading

    def next(self, made: Sequence[dict[str, Any]], skip: Container[str] = ()
             ) -> tuple[str, str, list[str]]:
        """The theme with the fewest of the ideas ``made`` so far that has something to offer, its
        text, and the links still unused. Not one of ``skip``."""
        free = [x for x in self.links if not any(x in i["pitch"] for i in made)]
        share = [i["from"] for i in made]
        for theme in sorted(THEMES, key=share.count):
            if theme in skip:
                continue
            text = THEMES[theme]
            if theme == "links" and len(free) >= PICKED:
                text = prompt("links", links="\n".join(f"{k}. {x}" for k, x in enumerate(free, 1)))
            elif theme == "reading" and (found := self.reading()):
                text = prompt("reading", text=found.replace("reading>", "reading"))  # no early end
            if text:
                return theme, text, free
        raise BadAnswer("no theme gave usable pitches")
