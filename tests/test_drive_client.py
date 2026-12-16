"""The stdlib Drive/Sheets client: header mapping, retries, auth errors,
call logging that never leaks ids, and find-or-create of a spreadsheet inside the folder."""
import http.client
import json
import logging
import ssl
from pathlib import Path
from urllib.parse import unquote

import pytest

from algua.funnel.drive import DriveClient
from algua.funnel.google import DriveError

FOLDER = "FOLDERID123"
SHEET = "SHEETID456"


class FakeTransport:
    """Scripted Google: the token endpoint always answers; everything else goes to `handler`."""

    def __init__(self, handler, *, token_status: int = 200, token_body: dict | None = None):
        self.handler = handler
        self.calls: list[tuple[str, str]] = []
        self.token_status = token_status
        self.token_body = token_body or {"access_token": "tok", "expires_in": 3600}

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        if url.startswith("https://oauth2.googleapis.com/token"):
            return self.token_status, json.dumps(self.token_body).encode()
        status, payload = self.handler(method, unquote(url), body)
        return status, json.dumps(payload).encode()


def _creds(tmp_path: Path) -> Path:
    p = tmp_path / "drive.json"
    p.write_text(json.dumps({"client_id": "c", "client_secret": "s", "refresh_token": "r"}))
    return p


def _sheet_router(values: list[list[str]]):
    """Folder has one spreadsheet with one tab `t` holding `values`."""
    def handler(method, url, body):
        if "drive/v3/files" in url and method == "GET":
            return 200, {"files": [{"id": SHEET, "name": "S"}]}
        if url.endswith("fields=sheets.properties.title"):
            return 200, {"sheets": [{"properties": {"title": "t"}}]}
        if "/values/" in url and method == "GET":
            return 200, {"values": values}
        return 200, {}
    return handler


def _client(tmp_path, transport, **kw) -> DriveClient:
    return DriveClient(FOLDER, _creds(tmp_path), transport=transport, sleep=lambda _s: None, **kw)


def test_read_tab_maps_rows_by_header_not_order(tmp_path):
    t = FakeTransport(_sheet_router([["status", "id", "idea"], ["", "r1", "buy dips"], []]))
    rows = _client(tmp_path, t).read_tab("S", "t", required=["idea"])
    assert rows == [{"status": "", "id": "r1", "idea": "buy dips", "_row": "2"}]


def test_read_tab_pads_short_rows(tmp_path):
    t = FakeTransport(_sheet_router([["id", "idea", "status"], ["r1", "x"]]))
    rows = _client(tmp_path, t).read_tab("S", "t", required=[])
    assert rows == [{"id": "r1", "idea": "x", "status": "", "_row": "2"}]


def test_read_tab_missing_required_header_raises_schema(tmp_path):
    t = FakeTransport(_sheet_router([["id", "why"]]))
    with pytest.raises(DriveError) as exc:
        _client(tmp_path, t).read_tab("S", "t", required=["idea"])
    assert exc.value.code == "drive_schema"
    assert "missing header idea" in str(exc.value)


def test_retries_429_then_succeeds(tmp_path):
    sleeps: list[float] = []
    state = {"n": 0}
    base = _sheet_router([["id"], ["a"]])

    def handler(method, url, body):
        if "/values/" in url:
            state["n"] += 1
            if state["n"] <= 2:
                return 429, {"error": "rate"}
        return base(method, url, body)

    client = DriveClient(FOLDER, _creds(tmp_path), transport=FakeTransport(handler),
                         sleep=sleeps.append)
    assert client.read_tab("S", "t", required=["id"]) == [{"id": "a", "_row": "2"}]
    assert len(sleeps) == 2


def test_exhausted_5xx_raises_unavailable(tmp_path):
    def handler(method, url, body):
        return 503, {"error": "down"}
    with pytest.raises(DriveError) as exc:
        _client(tmp_path, FakeTransport(handler)).read_tab("S", "t", required=[])
    assert exc.value.code == "drive_unavailable"


def test_other_4xx_raises_http(tmp_path):
    def handler(method, url, body):
        return 404, {"error": "nope"}
    with pytest.raises(DriveError) as exc:
        _client(tmp_path, FakeTransport(handler)).read_tab("S", "t", required=[])
    assert exc.value.code == "drive_http"


def test_an_expired_token_is_renewed_once(tmp_path):
    state = {"refused": 1}
    base = _sheet_router([["id"], ["a"]])

    def handler(method, url, body):
        if "/values/" in url and state["refused"]:
            state["refused"] -= 1
            return 401, {}
        return base(method, url, body)

    t = FakeTransport(handler)
    assert _client(tmp_path, t).read_tab("S", "t", required=[])
    assert sum("oauth2" in u for _, u in t.calls) == 2
    state["refused"] = 2
    with pytest.raises(DriveError) as exc:
        _client(tmp_path, t).read_tab("S", "t", required=[])
    assert exc.value.code == "drive_auth" and str(exc.value).startswith("drive_auth: ")


def test_a_rate_limit_told_as_403_is_waited_out(tmp_path):
    answers = [(403, {"error": {"errors": [{"reason": "userRateLimitExceeded"}]}}),
               (200, {"webViewLink": "x"}), (403, {"error": "forbidden"})]
    client = _client(tmp_path, FakeTransport(lambda *a: answers.pop(0)))
    assert client.add_file("a", "b") == "x"
    with pytest.raises(DriveError) as exc:
        client.add_file("a", "b")
    assert exc.value.code == "drive_http"


@pytest.mark.parametrize("raw", [b"<html>proxy</html>", b"{}", b"[]", b'{"webViewLink": null}'])
def test_an_answer_of_the_wrong_form_is_a_drive_error(tmp_path, raw):
    class Odd(FakeTransport):
        def __call__(self, method, url, headers, body):
            got = super().__call__(method, url, headers, body)
            return got if "oauth2" in url else (200, raw)

    with pytest.raises(DriveError) as exc:
        _client(tmp_path, Odd(lambda *a: (200, {}))).add_file("a", "b")
    assert exc.value.code == "drive_http"


@pytest.mark.parametrize("error", [http.client.IncompleteRead(b""), ssl.SSLError("cut"), OSError()])
def test_a_cut_connection_is_unavailable(tmp_path, error):
    def handler(method, url, body):
        raise error

    with pytest.raises(DriveError) as exc:
        _client(tmp_path, FakeTransport(handler)).read_tab("S", "t", required=[])
    assert exc.value.code == "drive_unavailable"


def test_a_sign_in_file_of_the_wrong_form_is_an_auth_error(tmp_path):
    client = _client(tmp_path, FakeTransport(_sheet_router([["id"]])))
    (tmp_path / "drive.json").write_text("[]")
    with pytest.raises(DriveError) as exc:
        client.read_tab("S", "t", required=[])
    assert exc.value.code == "drive_auth"


def test_a_new_sheet_is_not_made_twice_after_a_5xx(tmp_path):
    sent = []

    def handler(method, url, body):
        sent.append(method)
        return (503, {}) if method == "POST" else (200, {"files": []})

    with pytest.raises(DriveError):
        _client(tmp_path, FakeTransport(handler)).sheet_id("S", ["t"])
    assert sent.count("POST") == 1


def test_revoked_refresh_token_raises_auth(tmp_path):
    t = FakeTransport(_sheet_router([["id"]]), token_status=400,
                      token_body={"error": "invalid_grant"})
    with pytest.raises(DriveError) as exc:
        _client(tmp_path, t).read_tab("S", "t", required=[])
    assert exc.value.code == "drive_auth"


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def test_every_call_logs_drive_call_without_ids(tmp_path):
    # A handler on the logger itself, not caplog: once anything configures the `algua` root
    # logger (propagate=False), records never reach pytest's capture handler.
    t = FakeTransport(_sheet_router([["id"], ["a"]]))
    logger = logging.getLogger("algua.drive")
    handler, old_level = _Collect(), logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        _client(tmp_path, t).read_tab("S", "t", required=[])
    finally:
        logger.removeHandler(handler)
        logger.setLevel(old_level)
    records = handler.records
    api_calls = [c for c in t.calls if "oauth2" not in c[1]]
    assert len(records) == len(api_calls) > 0
    for r in records:
        fields = r.fields
        assert fields["event"] == "drive_call" and "op" in fields and "ms" in fields
        blob = r.getMessage() + json.dumps(fields, default=str)
        assert not any(x in blob for x in (FOLDER, SHEET, "Bearer", '"tok"'))


def test_sheet_id_creates_missing_sheet_in_folder_and_caches(tmp_path):
    created: list[dict] = []

    def handler(method, url, body):
        if "drive/v3/files" in url and method == "GET":
            return 200, {"files": []}
        if "drive/v3/files" in url and method == "POST":
            created.append(json.loads(body))
            return 200, {"id": SHEET}
        if url.endswith("fields=sheets.properties.title"):
            return 200, {"sheets": [{"properties": {"title": "Sheet1"}}]}
        return 200, {}

    t = FakeTransport(handler)
    client = _client(tmp_path, t)
    assert client.sheet_id("Inbox", ["ideas"]) == SHEET
    assert created == [{"name": "Inbox", "mimeType": "application/vnd.google-apps.spreadsheet",
                        "parents": [FOLDER]}]
    assert any(":batchUpdate" in u and m == "POST" for m, u in t.calls)  # tab `ideas` added
    n = len(t.calls)
    assert client.sheet_id("Inbox", ["ideas"]) == SHEET
    assert len(t.calls) == n


def test_token_endpoint_5xx_is_retried_then_succeeds(tmp_path):
    state = {"n": 0}

    class Flaky(FakeTransport):
        def __call__(self, method, url, headers, body):
            if url.startswith("https://oauth2.googleapis.com/token"):
                state["n"] += 1
                if state["n"] <= 2:
                    return 503, b"{}"
            return super().__call__(method, url, headers, body)

    rows = _client(tmp_path, Flaky(_sheet_router([["id"], ["a"]]))).read_tab("S", "t", [])
    assert rows == [{"id": "a", "_row": "2"}] and state["n"] == 3


def test_token_response_without_access_token_is_auth_error(tmp_path):
    t = FakeTransport(_sheet_router([["id"]]), token_body={"expires_in": 3600})
    with pytest.raises(DriveError) as exc:
        _client(tmp_path, t).read_tab("S", "t", required=[])
    assert exc.value.code == "drive_auth"


@pytest.mark.parametrize("folder, file", [(None, "drive.json"), (FOLDER, "nope.json")])
def test_missing_settings_raise_auth(tmp_path, monkeypatch, folder, file):
    _creds(tmp_path)
    monkeypatch.setenv("ALGUA_DRIVE_CREDENTIALS", str(tmp_path / file))
    monkeypatch.delenv("ALGUA_DRIVE_FOLDER_ID", raising=False)
    if folder:
        monkeypatch.setenv("ALGUA_DRIVE_FOLDER_ID", folder)
    with pytest.raises(DriveError) as exc:
        DriveClient.from_env()
    assert exc.value.code == "drive_auth"


def test_a_copys_name_stays_out_of_the_error(tmp_path):
    with pytest.raises(DriveError) as exc:
        _client(tmp_path, FakeTransport(lambda *a: (400, {}))).add_file("gold_gap.txt", "x")
    assert "gold_gap" not in str(exc.value)


def test_add_file_puts_the_text_in_the_folder_and_returns_its_link(tmp_path):
    sent = []

    def handler(method, url, body):
        sent.append((method, url, body.decode()))
        return 200, {"webViewLink": "https://drive.example/x"}

    link = _client(tmp_path, FakeTransport(handler)).add_file("gap.txt", "rule = 1\nü")
    (method, url, body), = sent
    assert link == "https://drive.example/x" and method == "POST" and "/upload/" in url
    assert FOLDER in body and "rule = 1\nü" in body
