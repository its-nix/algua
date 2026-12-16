"""Write safety of the Drive client: no duplicate rows from retries, a
renamed required header is an error, owner columns survive rewrites, and quota-friendly I/O."""
import json

import pytest

from algua.funnel import drive, google
from algua.funnel.google import DriveError
from tests.test_drive_client import SHEET, FakeTransport, _client


class SheetSim:
    """A tiny in-memory Sheets/Drive server: one spreadsheet, real A1 writes."""

    def __init__(self, values: list[list[str]], *, files: int = 1):
        self.values = [list(r) for r in values]
        self.files = files
        self.ops: list[str] = []
        self.fail: dict[str, int] = {}  # op -> HTTP status returned once

    def __call__(self, method, url, body):
        if "drive/v3/files" in url:
            self.ops.append("find")
            return 200, {"files": [{"id": f"{SHEET}{i}", "name": "S"}
                                   for i in range(self.files)]}
        if url.endswith("fields=sheets.properties.title"):
            return 200, {"sheets": [{"properties": {"title": "t"}}]}
        op = ("append" if ":append" in url
              else "update" if "values:batchUpdate" in url
              else "write" if method == "PUT" else "read")
        self.ops.append(op)
        if op in self.fail:
            return self.fail.pop(op), {"error": "x"}
        data = json.loads(body) if body else {}
        if op != "read":  # or "=1+1" would become a formula
            assert "valueInputOption=RAW" in url or data["valueInputOption"] == "RAW"
        if op == "read":
            return 200, {"values": self.values}
        if op == "append":
            self.values += data["values"]
        elif op == "write":
            for i, row in enumerate(data["values"]):
                while len(self.values) <= i:
                    self.values.append([])
                self.values[i] = list(row)
        elif op == "update":
            for d in data["data"]:
                a1 = d["range"].split("!")[1]
                col, r = ord(a1[0]) - 65, int(a1[1:]) - 1
                row = self.values[r]
                while len(row) <= col:
                    row.append("")
                row[col] = d["values"][0][0]
        return 200, {}


def _c(tmp_path, sim):
    return _client(tmp_path, FakeTransport(sim))


def test_append_is_not_retried_after_a_5xx(tmp_path):
    sim = SheetSim([["id"]])
    sim.fail["append"] = 503
    with pytest.raises(DriveError) as exc:
        _c(tmp_path, sim).append_rows("S", "t", [{"id": "a"}])
    assert exc.value.code == "drive_unavailable"
    assert sim.ops.count("append") == 1  # the server may have committed it: never send twice


def test_append_is_retried_after_a_429(tmp_path):
    sim = SheetSim([["id"]])
    sim.fail["append"] = 429  # a rate-limited request was not processed
    _c(tmp_path, sim).append_rows("S", "t", [{"id": "a"}])
    assert sim.values == [["id"], ["a"]]


def test_two_spreadsheets_with_one_name_is_a_schema_error(tmp_path):
    with pytest.raises(DriveError) as exc:
        _c(tmp_path, SheetSim([["id"]], files=2)).read_tab("S", "t", [])
    assert exc.value.code == "drive_schema" and "2 spreadsheets named 'S'" in str(exc.value)


def test_renamed_required_header_raises_instead_of_adding_a_column(tmp_path):
    sim = SheetSim([["id", "Idea"], ["r1", "buy dips"]])
    with pytest.raises(DriveError) as exc:
        _c(tmp_path, sim).ensure_header("S", "t", ["id", "idea", "status"],
                                        required=["id", "idea"])
    assert exc.value.code == "drive_schema" and "missing header idea" in str(exc.value)
    assert sim.values[0] == ["id", "Idea"]


def test_ensure_header_writes_empty_tab_and_adds_optional_columns(tmp_path):
    sim = SheetSim([])
    _c(tmp_path, sim).ensure_header("S", "t", ["id", "idea"], required=["id"])
    assert sim.values == [["id", "idea"]]
    sim2 = SheetSim([["id", "mine"]])
    _c(tmp_path, sim2).ensure_header("S", "t", ["id", "idea"], required=["id"])
    assert sim2.values[0] == ["id", "mine", "idea"]


def test_a_column_moved_between_two_writes_is_followed(tmp_path):
    sim = SheetSim([["id", "status"], ["a", ""]])
    c = _c(tmp_path, sim)
    c.update_cells("S", "t", 2, {"status": "one"})
    sim.values = [["status", "id"], ["one", "a"]]
    c.update_cells("S", "t", 2, {"status": "two"})
    c.append_rows("S", "t", [{"id": "b"}])
    assert sim.values == [["status", "id"], ["two", "a"], ["", "b"]]


@pytest.mark.parametrize("error", [TimeoutError(), ConnectionResetError()])
def test_an_append_cut_off_is_sent_once(tmp_path, error):
    sim, sent = SheetSim([["id"]]), []

    def cut(method, url, body):
        if ":append" in url:
            sent.append(url)
            raise error
        return sim(method, url, body)

    with pytest.raises(DriveError) as exc:
        _client(tmp_path, FakeTransport(cut)).append_rows("S", "t", [{"id": "a"}])
    assert exc.value.code == "drive_unavailable" and len(sent) == 1


@pytest.mark.parametrize("name", ["status", "_row"])
def test_two_columns_of_one_name_are_refused(tmp_path, name):
    c = _c(tmp_path, SheetSim([["id", name, name, "", ""], ["a", "x", "y"]]))
    for call in (lambda: c.read_tab("S", "t", []), lambda: c.append_rows("S", "t", [{"id": "b"}]),
                 lambda: c.update_cells("S", "t", 2, {"status": "z"})):
        with pytest.raises(DriveError, match="in columns B, C") as exc:
            call()
        assert "status" not in str(exc.value)  # the owner's words stay out of logs


def test_nothing_is_dropped_without_a_word(tmp_path):
    for header in ([], [["id"]]):
        c = _c(tmp_path, SheetSim(header))
        with pytest.raises(DriveError, match="missing header status"):
            c.append_rows("S", "t", [{"status": "x"}])
        with pytest.raises(DriveError, match="missing header status"):
            c.update_cells("S", "t", 2, {"status": "x"})
    with pytest.raises(DriveError, match="missing header"):  # a column without a name
        _c(tmp_path, SheetSim([["id", ""]])).update_cells("S", "t", 2, {"": "x"})
    with pytest.raises(ValueError, match="header"):
        c.update_cells("S", "t", 1, {"id": "x"})


def test_cells_beyond_z_and_a_quote_in_a_tabs_name():
    assert [drive._col(n) for n in (0, 25, 26, 701, 702)] == ["A", "Z", "AA", "ZZ", "AAA"]
    assert drive._a1("owner's", "B2") == "'owner''s'!B2"


def test_429_backoff_outlasts_a_one_minute_quota_window():
    assert sum(google._BACKOFF * 2 ** i for i in range(google._ATTEMPTS - 1)) >= 60


def test_drive_secret_files_are_gitignored():
    """The consent output and the OAuth client file must never be committed to this
    public repository, wherever an operator runs the consent script from."""
    import subprocess
    from pathlib import Path
    repo = Path(__file__).resolve().parents[1]
    if not (repo / ".git").exists():
        pytest.skip("not a git checkout")
    for name in ("drive.json", "client_secret.json", "client_secret_123.apps.json",
                 "scripts/drive.json"):
        proc = subprocess.run(["git", "check-ignore", "-q", name], cwd=repo)
        assert proc.returncode == 0, f"{name} is not gitignored"
