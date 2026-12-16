"""A small Google Drive v3 + Sheets v4 client. Restored 2026-12-16 from the connector of November
2026 (`e2adc1b4^`), minus what the Ideas sheet does not need.

The sign-in sees only files this client made itself, so it also makes the spreadsheet and its tabs.
"""
import json
import os
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from urllib.parse import quote, urlencode
from uuid import uuid4

from algua.funnel.google import DriveError, Google, Transport, part

_DRIVE = "https://www.googleapis.com/drive/v3/files"
_UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
_SHEETS = "https://sheets.googleapis.com/v4/spreadsheets"
_SHEET_MIME = "application/vnd.google-apps.spreadsheet"
ROW = "_row"  # where a row read from a tab keeps its number


def _col(index: int) -> str:
    """0-based column index -> A1 letters."""
    out = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def _a1(tab: str, cells: str = "") -> str:
    name = "'" + tab.replace("'", "''") + "'"
    return f"{name}!{cells}" if cells else name


def _range(tab: str, cells: str = "") -> str:
    return quote(_a1(tab, cells), safe="")


class DriveClient(Google):
    def __init__(self, folder_id: str, credentials_path: Path, *,
                 transport: Transport | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        super().__init__(credentials_path, transport=transport, sleep=sleep)
        self._folder = folder_id
        self._sheet_ids: dict[str, str] = {}
        self._tabs: dict[str, set[str]] = {}

    @classmethod
    def from_env(cls) -> "DriveClient":
        folder, path = (os.environ.get(f"ALGUA_DRIVE_{x}") for x in ("FOLDER_ID", "CREDENTIALS"))
        if not folder:
            raise DriveError("drive_auth", "ALGUA_DRIVE_FOLDER_ID is not set")
        if not path or not Path(path).is_file():
            raise DriveError("drive_auth", "ALGUA_DRIVE_CREDENTIALS is unset or unreadable")
        return cls(folder, Path(path))

    def add_file(self, name: str, text: str) -> str:
        """A new plain-text file in the folder; its link, which holds a file id and must not be
        logged. Never replaces one."""
        mark = f"algua-{uuid4().hex}"  # nothing in ``text`` can end its part
        about = json.dumps({"name": name, "mimeType": "text/plain", "parents": [self._folder]})
        body = (f"--{mark}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{about}\r\n"
                f"--{mark}\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\n{text}\r\n--{mark}--")
        got = self._call("POST", f"{_UPLOAD}?uploadType=multipart&fields=webViewLink",
                         op="add_file", idempotent=False,
                         raw_body=(f"multipart/related; boundary={mark}", body.encode()))
        return part(got, "webViewLink")

    # --- files and tabs ---------------------------------------------------------------------
    def sheet_id(self, name: str, tabs: Sequence[str]) -> str:
        """Find the spreadsheet `name` in the folder (create it if absent) and ensure its tabs."""
        sid = self._sheet_ids.get(name)
        if sid is None:
            esc = name.replace("\\", "\\\\").replace("'", "\\'")
            q = (f"'{self._folder}' in parents and name='{esc}' and mimeType='{_SHEET_MIME}' "
                 "and trashed=false")
            found = self._call("GET", f"{_DRIVE}?{urlencode({'q': q, 'fields': 'files(id,name)'})}",
                               op="find_sheet", file=name).get("files") or []
            if len(found) > 1:
                raise DriveError("drive_schema", f"{len(found)} spreadsheets named {name!r} in "
                                 "the Algua folder; keep one (trash the others)")
            if found:
                sid = part(found, 0, "id")
            else:
                sid = part(self._call("POST", _DRIVE, op="create_sheet", file=name,
                                       idempotent=False, body={
                                           "name": name, "mimeType": _SHEET_MIME,
                                           "parents": [self._folder]}), "id")
            self._sheet_ids[name] = sid
        if name not in self._tabs:
            meta = self._call("GET", f"{_SHEETS}/{sid}?fields=sheets.properties.title",
                              op="list_tabs", file=name)
            self._tabs[name] = {part(s, "properties", "title") for s in meta.get("sheets") or []}
        missing = [t for t in tabs if t not in self._tabs[name]]
        if missing:
            self._call("POST", f"{_SHEETS}/{sid}:batchUpdate", op="add_tabs", file=name,
                       idempotent=False, body={"requests": [
                           {"addSheet": {"properties": {"title": t}}} for t in missing]})
            self._tabs[name].update(missing)
        return sid

    def _values(self, sheet: str, tab: str, cells: str = "") -> list[list[str]]:
        sid = self.sheet_id(sheet, [tab])
        got = self._call("GET", f"{_SHEETS}/{sid}/values/{_range(tab, cells)}", op="read",
                         file=sheet, tab=tab)
        return [[str(c) for c in row] for row in got.get("values") or []]

    def _header(self, sheet: str, tab: str) -> list[str]:
        """Read again for every write: the owner may move a column at any time."""
        return self._names(sheet, tab, self._values(sheet, tab, "1:1"))

    @staticmethod
    def _names(sheet: str, tab: str, values: list[list[str]]) -> list[str]:
        """The columns' names; two alike would be read from one and written to the other."""
        names = [h.strip() for h in values[0]] if values else []
        bad = [_col(i) for i, h in enumerate(names) if h == ROW or (h and names.count(h) > 1)]
        if bad:  # where, not what: the owner's own words stay out of logs
            raise DriveError("drive_schema", f"{sheet}/{tab}: one name twice, or {ROW}, in columns "
                             f"{', '.join(bad)}")
        return names

    @staticmethod
    def _has(sheet: str, tab: str, header: Sequence[str], needed: Iterable[str]) -> None:
        if missing := [h for h in needed if not h or h not in header]:
            raise DriveError("drive_schema", f"{sheet}/{tab}: missing header {', '.join(missing)}")

    def _write_header(self, sheet: str, tab: str, header: list[str]) -> None:
        sid = self.sheet_id(sheet, [tab])
        self._call("PUT", f"{_SHEETS}/{sid}/values/{_range(tab, 'A1')}?valueInputOption=RAW",
                   op="write_header", file=sheet, tab=tab, body={"values": [header]})

    def read_tab(self, sheet: str, tab: str, required: Sequence[str]) -> list[dict[str, str]]:
        values = self._values(sheet, tab)
        header = self._names(sheet, tab, values)
        self._has(sheet, tab, header, required)
        rows: list[dict[str, str]] = []
        for i, raw in enumerate(values[1:], start=2):
            if not any(c.strip() for c in raw):
                continue
            row = {h: (raw[j] if j < len(raw) else "") for j, h in enumerate(header) if h}
            row[ROW] = str(i)
            rows.append(row)
        return rows

    def ensure_header(self, sheet: str, tab: str, header: Sequence[str],
                      required: Sequence[str] = ()) -> None:
        """Write `header` into an empty tab. On an existing tab a missing REQUIRED column is a
        `drive_schema` error (the owner renamed or deleted it; adding a fresh empty column would
        silently ignore their data). Missing optional columns are appended on the right."""
        current = self._header(sheet, tab)
        if not current:
            self._write_header(sheet, tab, list(header))
            return
        self._has(sheet, tab, current, required)
        merged = current + [h for h in header if h not in current]
        if merged != current:
            self._write_header(sheet, tab, merged)

    def append_rows(self, sheet: str, tab: str, rows: Sequence[Mapping[str, str]]) -> None:
        if not rows:
            return
        header = self._header(sheet, tab)
        self._has(sheet, tab, header, dict.fromkeys(k for r in rows for k in r))
        sid = self.sheet_id(sheet, [tab])
        values = [[str(r.get(h, "")) for h in header] for r in rows]
        self._call("POST", f"{_SHEETS}/{sid}/values/{_range(tab, 'A1')}:append?"
                   "valueInputOption=RAW&insertDataOption=INSERT_ROWS",
                   op="append", file=sheet, tab=tab, rows=len(rows), body={"values": values},
                   idempotent=False)

    def update_cells(self, sheet: str, tab: str, row: int, values: Mapping[str, str]) -> None:
        if row < 2:
            raise ValueError("row 1 is the header")
        if not values:
            return
        header = self._header(sheet, tab)
        self._has(sheet, tab, header, values)
        sid = self.sheet_id(sheet, [tab])
        data = [{"range": _a1(tab, f"{_col(header.index(key))}{row}"), "values": [[str(value)]]}
                for key, value in values.items()]
        self._call("POST", f"{_SHEETS}/{sid}/values:batchUpdate", op="update", file=sheet,
                   tab=tab, rows=1, body={"valueInputOption": "RAW", "data": data})
