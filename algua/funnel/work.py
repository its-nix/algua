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
from typing import Any, Protocol

from algua.funnel.ask import Ask, BadAnswer, NoAgent, NoModel, ask_json
from algua.funnel.card import check_card, too_small
from algua.funnel.google import DriveError
from algua.funnel.ledger import Refused
from algua.funnel.pitches import pick, source
from algua.funnel.progress import (
    BROKEN,
    FAULTS,
    count_cards,
    note_pitches,
    refuse,
    summary,
)
from algua.funnel.sheet import Sheet, card_text, sheet_row
from algua.funnel.themes import Themes, prompt
from algua.primitives.atomic_io import write_text_atomic

CODE_TRIES = 3
DEFECTS = ("peeks", "no_data", "repeat", "not_tradable", "contradiction")
LESSONS = 60  # the latest lessons shown to writers


class Funnel(Protocol):
    """The funnel's commands on one idea (``algua funnel ...``), as dictionaries."""

    def check(self, file: Path) -> dict[str, Any]: ...
    def test(self, file: Path, link: bool, theme: str) -> dict[str, Any]: ...
    def losses(self, name: str) -> dict[str, Any]: ...
    def fix(self, name: str, fix: str) -> dict[str, Any]: ...
    def screen(self, name: str) -> dict[str, Any]: ...


class Work:
    def __init__(self, home: Path, writer: Ask, critic: Ask, funnel: Funnel, sheet: Sheet,
                 facts: dict[str, Any], tried: Iterable[str] = (), themes: Themes | None = None,
                 log: Callable[[str], None] = lambda _: None) -> None:
        self.home, self.writer, self.critic, self.funnel = home, writer, critic, funnel
        self.sheet, self.facts, self.log = sheet, facts, log
        self.old_names, self.themes = sorted(tried), themes or Themes()
        self.useless: set[str] = set()  # themes whose pitches this run could not use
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
            if not re.fullmatch(r"f\d{4}", id) or (self.home / "ideas" / f"{id}.json").exists():
                id = self.next_id()
                self.sheet.claim(row, id)
            self.new(row["pitch"].strip(), row.get("who pays us", "").strip(),
                     source(row), id)

    def pitch(self, room: int) -> None:
        """At most ``room`` new ideas."""
        made = [i for i in self.ideas() if i["from"] not in ("owner", "blind")]
        earlier = _lines(i["pitch"] for i in self.ideas())
        theme, text, free = self.themes.next(made, self.useless)
        try:
            picked = pick(self.writer, self.critic, theme, free, earlier=earlier, about=text,
                          facts=self.facts, lessons=self.lessons(),
                          tried=", ".join(self.old_names) or "none")
        except BadAnswer as exc:
            self.log(f"{theme}: {exc}")
            self.useless.add(theme)
            note_pitches(self.home, False)
            return
        note_pitches(self.home, True)
        for p in picked[:room]:
            self.new(p["pitch"], p["who_pays"], theme)

    # --- steps 2 and 3 ------------------------------------------------------------------------
    def case(self, idea: dict[str, Any]) -> None:
        names = set(self.names())
        idea["card"] = ask_json(self.writer, prompt(
            "card", pitch=idea["pitch"], who_pays=idea["who_pays"] or "for you to work out",
            facts=self.facts, lessons=self.lessons(), objection=""),
                                lambda card: check_card(card, names))
        idea["step"] = "attack"
        if why := too_small(idea["card"], self.facts):
            self.stop(idea, why)

    def attack(self, idea: dict[str, Any]) -> None:
        # Ideas still waiting for their attack are left out: two of them could end each other. Only
        # reopened ideas wait together; a new one is finished before the next is pitched.
        waiting = {i["card"]["name"] for i in self.ideas() if i["step"] == "attack"}
        known = [n for n in self.names() if n not in waiting]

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
                                _verdict)
                if view["faithful"] is True:
                    idea["step"] = "test"
                    return
                got = {"error": f"it differs from the card: {view['difference']}"}
            problem = (f"\nYour last file was refused: {str(got['error'])[:600]}\nThat file:\n"
                       f"```python\n{source}```\n")
        self.stop(idea, f"code: {str(got['error'])[:300]}")

    def test(self, idea: dict[str, Any]) -> None:
        source = self.file(idea).read_text()
        idea["first_test"] = got = self.funnel.test(self.file(idea), idea["from"] == "links",
                                                    idea["from"])  # the ledger keeps its tag
        if "link" not in idea:
            idea["link"] = self.sheet.add_copy(
                f"{idea['id']} {idea['card']['name']}.txt", f"{card_text(idea)}\n\n{source}")
        idea |= {"step": "refine", "fixes": []}
        if not got["passed"]:
            failed = [k.replace("_", " ") for k, ok in got.get("checks", {}).items() if not ok]
            self.stop(idea, f"first test: failed {', '.join(failed) or got.get('error', 'error')}")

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

        choice = ask_json(self.writer, prompt(
            "fix", card=idea["card"], kept=", ".join(seen["kept"]) or "none",
            left=str(seen["tries_left"]), tried=idea["fixes"], trades=seen["trades"],
            menu=", ".join(seen["menu"])), on_menu)
        if choice["fix"] is None:
            idea["step"] = "screen"
            return
        idea["fixes"].append(choice | self.funnel.fix(idea["card"]["name"], choice["fix"]))

    def screen(self, idea: dict[str, Any]) -> None:
        got = self.funnel.screen(idea["card"]["name"])
        idea["screen"] = {"passed": got["passed"],
                          "failed": [k for k, ok in got["checks"].items() if not ok]}
        if got["passed"]:
            idea["step"] = "review"  # a person or another model reads the code before the exam
        else:
            # Writers read this. A link idea's failed checks stay in the record: a list without the
            # check on the late years alone would give that check away.
            named = [] if idea["from"] == "links" else idea["screen"]["failed"]
            self.stop(idea, f"screen: failed {', '.join(named).replace('_', ' ')}".strip())

    def lesson(self, idea: dict[str, Any]) -> None:
        early = {"first_test": idea["first_test"], "fixes": [
            {k: v for k, v in f.items() if k != "helps_late"} for f in idea.get("fixes", [])]
                 } if "first_test" in idea else {}
        line = self.writer(prompt("lesson", card=idea.get("card", idea["pitch"]),
                                  stopped=idea["stopped"], results=early or "not tested"))
        idea |= {"lesson": " ".join(line.split())[:300], "step": "done"}

    # --- the run ------------------------------------------------------------------------------
    def show(self, ideas: list[dict[str, Any]]) -> None:
        """The sheet is a view: a row Google refuses must not stop the batch."""
        for idea in self.sheet.write([sheet_row(i) for i in ideas]):
            self.log(f"{idea}: Google refused its row")

    def advance(self, idea: dict[str, Any]) -> None:
        """One step of one idea. An unusable answer ends the idea, never the run. A crash ends the
        run, and the next one tries again; after ``FAULTS`` crashes at a step the idea is put aside.
        A try is counted before it starts: what kills this run too (memory, time) then counts."""
        step, faults = idea["step"], idea.pop("faults", 0)
        before = json.loads(json.dumps(idea))
        if faults < FAULTS:
            self.save(before | {"faults": faults + 1})
            try:
                self.attempt(step, idea)
            except Exception as exc:
                away = isinstance(exc, DriveError) and exc.code != "drive_http"
                if away or isinstance(exc, NoModel | NoAgent):  # not this idea's doing
                    self.save(before | ({"faults": faults} if faults else {}))
                    raise
                faults += 1
                self.log(f"{idea['id']} {step}: crash {faults}: {type(exc).__name__}: {exc}")
                if faults < FAULTS:
                    raise
        if faults >= FAULTS:
            idea = before | {"faults": faults, "step": "done",
                             "stopped": f"{BROKEN} crashed {FAULTS} times at {step}"}
        self.save(idea)
        self.show([idea])
        self.log(f"{idea['id']} {step} -> {idea['stopped'] or idea['step']}")

    def attempt(self, step: str, idea: dict[str, Any]) -> None:
        try:
            getattr(self, step)(idea)
        except BadAnswer as exc:
            self.log(f"{idea['id']} {step}: {exc}")
            if step == "lesson":
                idea["step"] = "done"
            else:
                self.stop(idea, f"{step}: the model gave no usable answer")
        except Refused as exc:
            self.log(f"{idea['id']} {step}: {exc}")  # not for writers: it may quote the idea
            self.stop(idea, f"{step}: the funnel refused it")

    def run(self, cards: int) -> dict[str, Any]:
        """Until ``cards`` ideas in all have a card and every one of them is finished."""
        self.log(f"so far: {json.dumps(summary(self.ideas()))}")
        self.show(self.ideas())  # whatever a stop left behind
        while True:
            self.take_in()
            ideas = self.ideas()
            open_ = [i for i in ideas if i["step"] not in ("done", "review")]
            room = cards - count_cards(ideas)
            if not open_ and room <= 0:
                return summary(ideas)
            refuse(ideas, self.home)
            if open_:
                self.advance(open_[0])
            else:
                self.pitch(room)


def _verdict(x: Any) -> None:
    if x["faithful"] is not True and not x["difference"].strip():
        raise ValueError("faithful is true, or difference says what differs")


def _lines(items: Iterable[str]) -> str:
    return "\n".join(f"- {x}" for x in items) or "(none yet)"
