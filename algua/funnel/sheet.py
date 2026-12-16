"""The owner's view of every idea: one row each in the private Google Sheet **Ideas**.

The funnel's own record (``work``) is the truth; the sheet mirrors it. The one thing read back is a
new idea: a row with a pitch and no id. Rows are found by id each time, so the owner may sort,
filter and add columns freely.
"""

from collections.abc import Container, Mapping
from typing import Any, Protocol

from algua.funnel.google import DriveError

NAME, TAB = "Ideas", "ideas"
CELL = 40_000  # Google refuses a cell above 50,000 characters
HEADER = ("id", "pitch", "who pays us", "from", "markets", "card", "step", "result", "lesson",
          "frozen copy", "updated")


class Client(Protocol):
    def read_tab(self, sheet: str, tab: str, required: Any) -> list[dict[str, str]]: ...
    def ensure_header(self, sheet: str, tab: str, header: Any, required: Any = ()) -> None: ...
    def append_rows(self, sheet: str, tab: str, rows: Any) -> None: ...
    def update_cells(self, sheet: str, tab: str, row: int, values: Any) -> None: ...
    def add_file(self, name: str, text: str) -> str: ...


class Sheet:
    def __init__(self, client: Client) -> None:
        self.client = client
        client.ensure_header(NAME, TAB, HEADER, required=("id", "pitch"))

    def new_rows(self, known: Container[str]) -> list[dict[str, str]]:
        """Ideas the owner typed in: a pitch, and no id that is ``known``."""
        return [r for r in self.client.read_tab(NAME, TAB, ("id", "pitch"))
                if r["pitch"].strip() and r["id"].strip() not in known]

    def claim(self, row: Mapping[str, str], idea: str) -> None:
        self.client.update_cells(NAME, TAB, int(row["_row"]), {"id": idea})

    def add_copy(self, name: str, text: str) -> str:
        """The frozen card and code, next to the sheet; its link."""
        return self.client.add_file(name, text)

    def write(self, rows: list[dict[str, str]]) -> list[str]:
        """Bring the sheet up to date with ``rows``; only cells that differ are sent. Returns the
        ids of rows that Google refused."""
        there = {r["id"]: r for r in self.client.read_tab(NAME, TAB, ("id", "pitch")) if r["id"]}
        refused = []
        for row in rows:
            old = there.get(row["id"])
            try:
                if old is None:
                    self.client.append_rows(NAME, TAB, [row])
                elif changed := {k: v for k, v in row.items() if old.get(k, "") != v}:
                    self.client.update_cells(NAME, TAB, int(old["_row"]), changed)
            except DriveError as exc:
                if exc.code != "drive_http":
                    raise
                refused.append(row["id"])
        return refused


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


def _t(value: float | None) -> str:
    return "none" if value is None else f"{value:.1f}"


def sheet_row(idea: dict[str, Any]) -> dict[str, str]:
    card, test = idea.get("card", {}), idea.get("first_test", {})
    result = idea["stopped"] or {"review": "passed the screen; waiting for review"}.get(
        idea["step"], "")
    if "gross_t" in test:
        result += (f" [2010-2018: t {_t(test['gross_t'])} before costs, {_t(test['net_t'])} after, "
                   f"{test['trades']} trades]")
    kept = [f["fix"] for f in idea.get("fixes", []) if f["kept"]]
    if kept:
        result += f" [fixes kept: {', '.join(kept)}]"
    row = {"id": idea["id"], "pitch": idea["pitch"],
           "who pays us": card.get("who_pays") or idea["who_pays"], "from": idea["from"],
           "markets": ", ".join(card.get("markets", [])), "card": card_text(idea),
           "step": "finished" if idea["step"] == "done" else idea["step"],
           "result": result.strip(), "lesson": idea["lesson"],
           "frozen copy": idea.get("link", ""), "updated": idea["updated"]}
    return {k: v[:CELL] for k, v in row.items()}
