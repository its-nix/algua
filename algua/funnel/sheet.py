"""The owner's view of every idea: one row each in the private Google Sheet **Ideas**.

The funnel's own record (``work``) is the truth; the sheet mirrors it. The one thing read back is a
new idea: a row with a pitch and no id. Rows are found by id each time, so the owner may sort,
filter and add columns freely.
"""

from collections.abc import Container, Mapping
from typing import Any, Protocol

NAME, TAB = "Ideas", "ideas"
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

    def write(self, rows: list[dict[str, str]]) -> None:
        """Bring the sheet up to date with ``rows``; only cells that differ are sent."""
        there = {r["id"]: r for r in self.client.read_tab(NAME, TAB, ("id", "pitch")) if r["id"]}
        new = []
        for row in rows:
            old = there.get(row["id"])
            if old is None:
                new.append(row)
            elif changed := {k: v for k, v in row.items() if old.get(k, "") != v}:
                self.client.update_cells(NAME, TAB, int(old["_row"]), changed)
        self.client.append_rows(NAME, TAB, new)
