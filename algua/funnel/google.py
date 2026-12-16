"""Signing in to Google and calling it, over stdlib `urllib` (no new dependency: the root lockfile
is deployment identity).

Every API call logs one `drive_call` line naming the sheet/tab — never a file or folder id, so a
log can be pasted anywhere in this public repo's issues. Transient failures (429/5xx, network)
are retried with backoff, calls that are not safe to repeat only after a 429; everything else
raises a typed `DriveError`.
"""
import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from algua.observability.log import get_logger

Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]

_TOKEN_URL = "https://oauth2.googleapis.com/token"
_RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
# 2+4+8+16+32 = 62s of backoff: long enough to outlast Sheets' per-minute quota window.
_ATTEMPTS = 6
_BACKOFF = 2.0
_TIMEOUT_S = 30
_NETWORK = (OSError, http.client.HTTPException)  # URLError, timeouts and SSL errors are OSErrors

_log = get_logger("algua.drive")


class DriveError(RuntimeError):
    """`code` is one of drive_auth | drive_unavailable | drive_schema | drive_http."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code


def urllib_transport(method: str, url: str, headers: dict[str, str],
                     body: bytes | None) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as resp:  # noqa: S310 - https only
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def part(answer: Any, *path: str | int) -> str:
    """One value of Google's answer, which must be there."""
    try:
        for key in path:
            answer = answer[key]
    except (LookupError, TypeError):
        answer = None
    if answer is None:
        raise DriveError("drive_http", f"an answer without {path[-1]}")
    return str(answer)


class Google:
    """Signs in and calls; ``DriveClient`` says what."""

    def __init__(self, credentials_path: Path, *,
                 transport: Transport | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self._creds_path = credentials_path
        self._transport = transport or urllib_transport
        self._sleep = sleep
        self._token: str | None = None
        self._token_expiry = 0.0

    # --- auth -------------------------------------------------------------------------------
    def _access_token(self, *, force: bool = False) -> str:
        if self._token and not force and time.time() < self._token_expiry - 60:
            return self._token
        try:
            creds = json.loads(self._creds_path.read_text(encoding="utf-8"))
            form = urlencode({"client_id": creds["client_id"],
                              "client_secret": creds["client_secret"],
                              "refresh_token": creds["refresh_token"],
                              "grant_type": "refresh_token"}).encode()
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise DriveError("drive_auth", f"credentials unreadable: {type(exc).__name__}") from exc

        def send() -> tuple[int, bytes]:
            return self._transport(
                "POST", _TOKEN_URL, {"Content-Type": "application/x-www-form-urlencoded"}, form)

        status, raw = self._retry(send, _RETRY_STATUS, _NETWORK, "token endpoint")
        if status in _RETRY_STATUS:
            raise DriveError("drive_unavailable", f"token endpoint HTTP {status} after retries")
        if status != 200:
            raise DriveError("drive_auth", f"token refresh failed (HTTP {status})")
        try:
            payload = json.loads(raw or b"{}")
            token, lasts = str(payload["access_token"]), float(payload.get("expires_in", 3600))
        except (ValueError, KeyError, TypeError) as exc:
            raise DriveError("drive_auth", "token response has no access_token") from exc
        self._token, self._token_expiry = token, time.time() + lasts
        return token

    def _retry(self, send: Callable[[], tuple[int, bytes]], statuses: frozenset[int],
               errors: tuple[type[Exception], ...], op: str) -> tuple[int, bytes]:
        """``send`` again, with growing pauses, after one of ``statuses`` or ``errors``."""
        for attempt in range(_ATTEMPTS):
            last = attempt == _ATTEMPTS - 1
            try:
                status, raw = send()
                if status not in statuses or last:
                    return status, raw
            except _NETWORK as exc:
                if last or not isinstance(exc, errors):
                    raise DriveError("drive_unavailable", f"{op}: network failure") from exc
            self._sleep(_BACKOFF * 2**attempt)
        raise AssertionError("unreachable")

    # --- transport --------------------------------------------------------------------------
    def _call(self, method: str, url: str, *, op: str, file: str = "", tab: str = "",
              rows: int = 0, body: Any = None, idempotent: bool = True,
              raw_body: tuple[str, bytes] | None = None) -> dict[str, Any]:
        """One API call. A non-idempotent call (append, create) is retried ONLY on 429: a 5xx or a
        timeout may mean the server already committed it, and a second send would duplicate rows
        or files. The id-keyed callers converge on a re-run instead."""
        kind, data = "application/json", None if body is None else json.dumps(body).encode()
        if raw_body is not None:
            kind, data = raw_body
        retry_status = _RETRY_STATUS if idempotent else frozenset({429})

        def send_once() -> tuple[int, bytes]:
            headers = {"Authorization": f"Bearer {self._access_token()}",
                       "Content-Type": kind}
            t0 = time.monotonic()
            status = 0
            try:
                status, raw = self._transport(method, url, headers, data)
                return status, raw
            finally:
                _log.info("drive_call", extra={"fields": {
                    "event": "drive_call", "op": op, "file": file, "tab": tab, "rows": rows,
                    "ms": round((time.monotonic() - t0) * 1000), "ok": 200 <= status < 300,
                    "status": status}})

        def send() -> tuple[int, bytes]:
            status, raw = send_once()
            if status == 401:
                self._access_token(force=True)
                status, raw = send_once()
                if status == 401:
                    raise DriveError("drive_auth", f"{op}: unauthorized")
            limit = status == 403 and b"ateLimitExceeded" in raw  # Drive's other way to say 429
            return 429 if limit else status, raw

        status, raw = self._retry(send, retry_status, _NETWORK if idempotent else (), op)
        if status in _RETRY_STATUS:
            raise DriveError("drive_unavailable", f"{op}: HTTP {status} after retries")
        if not 200 <= status < 300:
            raise DriveError("drive_http", f"{op} {file} {tab}: HTTP {status}")
        try:
            answer = json.loads(raw or b"{}")
        except ValueError:
            answer = None
        if not isinstance(answer, dict):
            raise DriveError("drive_http", f"{op}: the answer is not a JSON object")
        return answer
