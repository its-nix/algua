"""Steps 1 to 6 for a batch of ideas: models answer questions, this script does everything else.

Each idea is one JSON file; its ``step`` says what comes next, so a stopped run goes on from there.
The writer model pitches, writes the card and the code, chooses fixes and writes the lesson. The
critic, a different model, picks, attacks, and compares the code with the card. Everything that
runs an idea's code goes through ``Funnel``, which the server runs in a jail.

Nothing here reads a price, a late-year number or an exam result, and no model sees one.
"""

import json
import re
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from string import Template
from typing import Any, Protocol

from algua.funnel.ask import Ask, BadAnswer, ask_json
from algua.funnel.sheet import Sheet
from algua.markets.specs import TRADED
from algua.primitives.atomic_io import write_text_atomic

PROMPTS = Path(__file__).with_name("prompts")
PITCHES, PICKED = 20, 3
COSTS, DAYS = 3.0, 20  # the case: gain against cost, and trading days a year
CODE_TRIES = 3
DEFECTS = ("peeks", "no_data", "repeat", "not_tradable", "contradiction")
LESSONS = 60  # the latest lessons shown to writers
THEMES = {
    "forced": "Who is forced to trade? Think of hedgers, index and fund rules, margin calls, "
              "deliveries, auctions, options dealers, central banks, tax and month-end dates, and "
              "people whose working hours end.",
    "failures": "Our own failures. Read the lessons below: what would make the opposite trade "
                "work, or the same cause at another hour, in another market, or on a larger move?",
    "other_fields": "Other fields. Take a mechanism from biology, traffic, insurance, epidemics, "
                    "queues, sport, weather or engineering, and find it in these markets.",
}


class Funnel(Protocol):
    """The funnel's commands on one idea (``algua funnel ...``), as dictionaries."""

    def check(self, file: Path) -> dict[str, Any]: ...
    def test(self, file: Path) -> dict[str, Any]: ...
    def losses(self, name: str) -> dict[str, Any]: ...
    def fix(self, name: str, fix: str) -> dict[str, Any]: ...
    def screen(self, name: str) -> dict[str, Any]: ...


def prompt(name: str, **values: Any) -> str:
    text = {k: v if isinstance(v, str) else json.dumps(v, indent=1) for k, v in values.items()}
    return Template((PROMPTS / f"{name}.md").read_text()).substitute(text)


class Work:
    def __init__(self, home: Path, writer: Ask, critic: Ask, funnel: Funnel, sheet: Sheet,
                 facts: dict[str, Any], tried: Iterable[str] = (),
                 log: Callable[[str], None] = lambda _: None) -> None:
        self.home, self.writer, self.critic, self.funnel = home, writer, critic, funnel
        self.sheet, self.facts, self.log = sheet, facts, log
        self.old_names = sorted(tried)
        (home / "ideas").mkdir(parents=True, exist_ok=True)

    # --- the record ---------------------------------------------------------------------------
    def ideas(self) -> list[dict[str, Any]]:
        return [json.loads(p.read_text()) for p in sorted((self.home / "ideas").glob("f*.json"))]

    def save(self, idea: dict[str, Any]) -> None:
        idea["updated"] = datetime.now(UTC).isoformat(timespec="minutes")
        write_text_atomic(json.dumps(idea, indent=1), self.home / "ideas" / f"{idea['id']}.json")

    def next_id(self) -> str:
        return f"f{max((int(i['id'][1:]) for i in self.ideas()), default=0) + 1:04d}"

    def new(self, pitch: str, who_pays: str, source: str, id: str = "") -> dict[str, Any]:
        idea = {"id": id or self.next_id(), "pitch": pitch, "who_pays": who_pays, "from": source,
                "step": "case", "stopped": None, "lesson": ""}
        self.save(idea)
        return idea

    def stop(self, idea: dict[str, Any], why: str) -> None:
        idea |= {"step": "lesson", "stopped": why}

    def names(self) -> list[str]:
        return self.old_names + [i["card"]["name"] for i in self.ideas() if "card" in i]

    def lessons(self) -> str:
        return _lines(i["lesson"] for i in self.ideas()[-LESSONS:] if i["lesson"])

    # --- step 1 -------------------------------------------------------------------------------
    def take_in(self) -> None:
        """The owner's own rows enter at step 2. The id goes into the sheet first: after a crash in
        between, the row has an id we do not know, and is taken in under it."""
        for row in self.sheet.new_rows({i["id"] for i in self.ideas()}):
            id = row["id"].strip()
            if not re.fullmatch(r"f\d{4}", id):
                id = self.next_id()
                self.sheet.claim(row, id)
            self.new(row["pitch"].strip(), row.get("who pays us", "").strip(), "owner", id)

    def pitch(self) -> None:
        made = [i for i in self.ideas() if i["from"] != "owner"]
        theme = list(THEMES)[len(made) // PICKED % len(THEMES)]
        earlier = _lines(i["pitch"] for i in self.ideas())

        def twenty(x: Any) -> None:
            if len(x) < PICKED or not all(p["pitch"].strip() and p["who_pays"].strip() for p in x):
                raise ValueError(f"a list of {PITCHES} pitches, each with who_pays")

        found = ask_json(self.writer, prompt(
            "pitch", theme=THEMES[theme], facts=self.facts, lessons=self.lessons(),
            pitches=earlier), twenty)[:PITCHES]

        def three(x: Any) -> None:
            if len(set(x)) != PICKED or not all(1 <= int(n) <= len(found) for n in x):
                raise ValueError(f"{PICKED} different numbers from 1 to {len(found)}")

        numbered = "\n".join(f"{n}. {p['pitch']} (Who pays: {p['who_pays']})"
                             for n, p in enumerate(found, 1))
        for n in ask_json(self.critic, prompt("pick", pitches=numbered, earlier=earlier,
                                              tried=", ".join(self.old_names) or "none"), three):
            self.new(found[int(n) - 1]["pitch"], found[int(n) - 1]["who_pays"], theme)

    # --- steps 2 and 3 ------------------------------------------------------------------------
    def case(self, idea: dict[str, Any]) -> None:
        names = set(self.names())

        def holds(card: Any) -> None:
            if not re.fullmatch(r"[a-z][a-z0-9_]{2,60}", card["name"]) or card["name"] in names:
                raise ValueError(f"{card['name']}: needs a new name of a-z, 0-9 and _")
            markets = card["markets"]
            if not markets or not set(markets) <= set(TRADED) or len(set(markets)) < len(markets):
                raise ValueError(f"markets must be among {list(TRADED)}, each once")
            if min(float(card["stop_pct"]), float(card["target_pct"])) <= 0:
                raise ValueError("stop_pct and target_pct must be above zero")
            if card["regime"] not in (None, "calm", "wild"):
                raise ValueError('regime is null, "calm" or "wild"')
            if not all(str(card[k]).strip() for k in ("signal", "entry", "exit", "who_pays")):
                raise ValueError("signal, entry, exit and who_pays must be filled")

        idea["card"] = ask_json(self.writer, prompt(
            "card", pitch=idea["pitch"], who_pays=idea["who_pays"] or "for you to work out",
            facts=self.facts, lessons=self.lessons(), objection=""), holds)
        idea["step"] = "attack"
        if why := self.too_small(idea["card"]):
            self.stop(idea, why)

    def too_small(self, card: dict[str, Any]) -> str | None:
        gain = float(card["expected_gain_pct"])
        dear = [m for m in card["markets"] if gain < COSTS * self.facts[m]["cost"]]
        if dear:
            return (f"the case: expects {gain:g}% of a day's range per trade, under {COSTS:g} "
                    f"times the cost in {', '.join(dear)}")
        if float(card["days_per_year"]) < DAYS:
            return f"the case: trades under {DAYS} days a year"
        return None

    def attack(self, idea: dict[str, Any]) -> None:
        known = [n for n in self.names() if n != idea["card"]["name"]]

        def proven(x: Any) -> None:
            if x["defect"] is not None and (x["defect"] not in DEFECTS or not x["proof"].strip()):
                raise ValueError(f"defect is null or one of {DEFECTS}, with its proof")
            if x["defect"] == "repeat" and x.get("repeats") not in known:
                raise ValueError("a repeat needs the exact name of an earlier idea")

        found = ask_json(self.critic, prompt("attack", card=idea["card"],
                                             tried=", ".join(known) or "none"), proven)
        idea["step"] = "code"
        if found["defect"]:
            self.stop(idea, f"attack: {found['defect'].replace('_', ' ')}. {found['proof']}")

    # --- step 4 -------------------------------------------------------------------------------
    def file(self, idea: dict[str, Any]) -> Path:
        return self.home / "code" / f"{idea['card']['name']}.py"

    def code(self, idea: dict[str, Any]) -> None:
        """Code that runs on invented prices and that the critic finds true to the card."""
        path, problem = self.file(idea), ""
        path.parent.mkdir(exist_ok=True)
        for _ in range(CODE_TRIES):
            source = self.writer(prompt("code", card=idea["card"], problem=problem))
            source = re.sub(r"^```(?:python)?\s*\n|\n```\s*$", "", source.strip()) + "\n"
            path.write_text(source)
            got = self.funnel.check(path)
            if got["ok"] and sorted(got["markets"]) != sorted(idea["card"]["markets"]):
                got = {"ok": False, "error": "MARKETS differ from the card's"}
            if got["ok"]:
                view = ask_json(self.critic, prompt("faithful", card=idea["card"], code=source),
                                lambda x: x["faithful"] or x["difference"][0])
                if view["faithful"] is True:
                    idea["step"] = "test"
                    return
                got = {"error": f"it differs from the card: {view['difference']}"}
            problem = (f"\nYour last file was refused: {str(got['error'])[:600]}\nThat file:\n"
                       f"```python\n{source}```\n")
        self.stop(idea, f"code: {str(got['error'])[:300]}")

    def test(self, idea: dict[str, Any]) -> None:
        source = self.file(idea).read_text()
        idea["first_test"] = got = self.funnel.test(self.file(idea))
        if "link" not in idea:
            idea["link"] = self.sheet.client.add_file(
                f"{idea['id']} {idea['card']['name']}.txt", f"{card_text(idea)}\n\n{source}")
        idea |= {"step": "refine", "fixes": []}
        if not got["passed"]:
            failed = [k.replace("_", " ") for k, ok in got.get("checks", {}).items() if not ok]
            self.stop(idea, f"first test: {', '.join(failed) or got.get('error', 'error')}")

    # --- steps 5 and 6 ------------------------------------------------------------------------
    def refine(self, idea: dict[str, Any]) -> None:
        """One fix a call, so that a stop in between loses nothing."""
        seen = self.funnel.losses(idea["card"]["name"])
        if seen["tries_left"] < 1:
            idea["step"] = "screen"
            return

        def on_menu(x: Any) -> None:
            if x["fix"] is not None and (x["fix"] not in seen["menu"] or not x["reason"].strip()):
                raise ValueError(f"fix is null or one of {seen['menu']}, with a reason")

        pick = ask_json(self.writer, prompt(
            "fix", card=idea["card"], kept=", ".join(seen["kept"]) or "none",
            left=str(seen["tries_left"]), tried=idea["fixes"], trades=seen["trades"],
            menu=", ".join(seen["menu"])), on_menu)
        if pick["fix"] is None:
            idea["step"] = "screen"
            return
        idea["fixes"].append(pick | self.funnel.fix(idea["card"]["name"], pick["fix"]))

    def screen(self, idea: dict[str, Any]) -> None:
        got = self.funnel.screen(idea["card"]["name"])
        idea["screen"] = {"passed": got["passed"],
                          "failed": [k for k, ok in got["checks"].items() if not ok]}
        if got["passed"]:
            idea["step"] = "review"  # a person or another model reads the code before the exam
        else:
            self.stop(idea, "screen: " + ", ".join(idea["screen"]["failed"]).replace("_", " "))

    def lesson(self, idea: dict[str, Any]) -> None:
        early = {k: idea[k] for k in ("first_test", "fixes") if k in idea}
        line = self.writer(prompt("lesson", card=idea.get("card", idea["pitch"]),
                                  stopped=idea["stopped"], results=early or "not tested"))
        idea |= {"lesson": " ".join(line.split())[:300], "step": "done"}

    # --- the run ------------------------------------------------------------------------------
    def advance(self, idea: dict[str, Any]) -> None:
        """One step of one idea. An unusable answer ends the idea, never the run."""
        step = idea["step"]
        try:
            getattr(self, step)(idea)
        except BadAnswer as exc:
            self.log(f"{idea['id']} {step}: {exc}")
            if step == "lesson":
                idea["step"] = "done"
            else:
                self.stop(idea, f"{step}: the model gave no usable answer")
        self.save(idea)
        self.sheet.write([sheet_row(idea)])
        self.log(f"{idea['id']} {step} -> {idea['stopped'] or idea['step']}")

    def run(self, cards: int) -> dict[str, Any]:
        """Until ``cards`` ideas in all have a card and every one of them is finished."""
        self.sheet.write([sheet_row(i) for i in self.ideas()])  # whatever a stop left behind
        while True:
            self.take_in()
            ideas = self.ideas()
            open_ = [i for i in ideas if i["step"] not in ("done", "review")]
            if open_:
                self.advance(open_[0])
            elif sum("card" in i for i in ideas) < cards:
                self.pitch()
            else:
                break
        return summary(ideas)


def summary(ideas: list[dict[str, Any]]) -> dict[str, Any]:
    ended: dict[str, int] = {}
    for i in ideas:
        at = i["stopped"].split(":")[0] if i["stopped"] else i["step"]
        ended[at] = ended.get(at, 0) + 1
    return {"ideas": len(ideas), "cards": sum("card" in i for i in ideas), "ended_at": ended,
            "to_review": [i["card"]["name"] for i in ideas if i["step"] == "review"]}


def card_text(idea: dict[str, Any]) -> str:
    c = idea.get("card")
    if not c:
        return ""
    return "\n".join([
        c["name"], f"Signal: {c['signal']}", f"Entry: {c['entry']}", f"Exit: {c['exit']}",
        f"Stop {c['stop_pct']}%, target {c['target_pct']}%, expected gain "
        f"{c['expected_gain_pct']}% of the average daily range",
        f"About {c['days_per_year']} days a year",
        f"Why it lasts: {c.get('why_it_lasts', '')}",
        f"What would prove it wrong: {c.get('what_would_prove_it_wrong', '')}"])


def sheet_row(idea: dict[str, Any]) -> dict[str, str]:
    card, test = idea.get("card", {}), idea.get("first_test", {})
    result = idea["stopped"] or {"review": "passed the screen; waiting for review"}.get(
        idea["step"], "")
    if "gross_t" in test:
        result += (f" [2010-2018: t {test['gross_t']:.1f} before costs, {test['net_t']:.1f} after, "
                   f"{test['trades']} trades]")
    kept = [f["fix"] for f in idea.get("fixes", []) if f["kept"]]
    if kept:
        result += f" [fixes kept: {', '.join(kept)}]"
    return {"id": idea["id"], "pitch": idea["pitch"],
            "who pays us": card.get("who_pays") or idea["who_pays"], "from": idea["from"],
            "markets": ", ".join(card.get("markets", [])), "card": card_text(idea),
            "step": "finished" if idea["step"] == "done" else idea["step"],
            "result": result.strip(), "lesson": idea["lesson"],
            "frozen copy": idea.get("link", ""), "updated": idea["updated"]}


def _lines(items: Iterable[str]) -> str:
    return "\n".join(f"- {x}" for x in items) or "(none yet)"
