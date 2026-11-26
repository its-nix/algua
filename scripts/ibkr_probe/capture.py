"""Observe decoded inbound callbacks on a separately authorized ib_async paper session."""

import inspect
import json
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, is_dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from typing import Any

from .orders import Package

DECODER_VERSION = "2.1.0"
CAPTURE_SOURCE = "paper_session_callbacks"
PAPER_ACCOUNT_ALIAS = "[paper-account]"
# Only these decoded callbacks carry an identity verified by the tap.
ACCOUNT_FIELDS = {
    "openOrder": ("order", "account"),
    "completedOrder": ("order", "account"),
    "execDetails": ("execution", "acctNumber"),
    "position": (None, "account"),
}

# Inspect inbound callbacks before ib_async merges openOrder into its cached Trade.
CALLBACKS = frozenset(
    {
        "openOrder",
        "openOrderEnd",
        "completedOrder",
        "completedOrdersEnd",
        "orderStatus",
        "orderBound",
        "execDetails",
        "execDetailsEnd",
        "commissionReport",
        "position",
        "positionEnd",
        "error",
    }
)


def _encode(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"unsupported capture field type {type(value).__name__}")


class _Inbound:
    def __init__(self, original: Any, observe: Callable[..., None]):
        self.original = original
        self.observe = observe

    def __getattr__(self, name: str) -> Any:
        callback = getattr(self.original, name)
        if name not in CALLBACKS:
            return callback

        def receive(*args: Any, **kwargs: Any) -> Any:
            self.observe(name, callback, args, kwargs)
            return callback(*args, **kwargs)

        return receive


@contextmanager
def capture_paper_session(
    session: Any,
    expected_paper_account: str,
    path: Path,
    *,
    case: str,
    variant: str,
    side: str,
    gateway_version: str,
    presets: str,
    package: Package,
) -> Iterator[None]:
    """Passive, single-connection tap. Call on the session's own event-loop thread.

    expected_paper_account is independently enrolled by the operator. The session must
    identify exactly that single IBKR DU paper account. No endpoint or order API is used.
    """

    def verified() -> bool:
        return bool(
            re.fullmatch(r"DU[0-9]+", expected_paper_account)
            and session.isConnected()
            and session.managedAccounts() == [expected_paper_account]
        )

    if not verified():
        raise ValueError("expected a verified single-account paper session")
    if any(order["account"] != expected_paper_account for order in package.orders.values()):
        raise ValueError("intended order account differs from the verified paper account")
    if (
        not re.fullmatch(r"P(0[1-9]|1[0-3])", case)
        or side not in {"long", "short"}
        or not all(s.strip() for s in (variant, gateway_version, presets))
    ):
        raise ValueError("incomplete probe metadata")
    if (package.orders["P"]["action"] == "BUY") != (side == "long"):
        raise ValueError("capture side differs from the intended entry")
    if path.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        raise ValueError("paper evidence belongs outside the source checkout")
    library_version = version("ib_async")
    if library_version != DECODER_VERSION:
        raise ValueError("capture requires ib_async 2.1.0 decoder callbacks")
    decoder = session.client.decoder
    original = decoder.wrapper
    if isinstance(original, _Inbound):
        raise ValueError("capture already active")

    with open(path, "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
        stopped_by: str | None = None
        failure: Exception | None = None

        def record(kind: str, payload: Any = None, **fields: Any) -> None:
            line = json.dumps(
                dict(kind=kind, arrival=datetime.now(UTC).isoformat(), payload=payload, **fields),
                default=_encode,
                allow_nan=False,
            )
            line = re.sub(
                r"(?<![A-Za-z0-9])(?:DU|U|DF|F)[0-9]+(?![A-Za-z0-9])",
                "[account]",
                line.replace(expected_paper_account, PAPER_ACCOUNT_ALIAS),
            )
            stream.write(line + "\n")
            stream.flush()
            os.fsync(stream.fileno())

        def stop(kind: str) -> None:
            nonlocal stopped_by
            if stopped_by is None and failure is None:
                stopped_by = kind
                record(kind)

        def disconnected() -> None:
            stop("disconnectedEvent")

        def observe(name: str, callback: Any, args: tuple, kwargs: dict) -> None:
            nonlocal failure
            if stopped_by is not None or failure is not None:
                return
            try:
                if not verified():
                    stop("identity_lost")
                    return
                values = inspect.signature(callback).bind(*args, **kwargs).arguments
                if name not in ACCOUNT_FIELDS:
                    # Status, commission, error and boundary events are correlated later.
                    record(name, values)
                    return
                container, field = ACCOUNT_FIELDS[name]
                account = (
                    getattr(values.get(container), field, None) if container else values.get(field)
                )
                if account != expected_paper_account:
                    stop("identity_lost")
                    return
                record(name, values)
            except Exception as exc:
                failure = exc

        record(
            "start",
            {
                "case": case,
                "variant": variant,
                "side": side,
                "gateway_version": gateway_version,
                "presets": presets,
                "ib_async": library_version,
                "server_version": session.client.serverVersion(),
                "intended": package,
            },
            source=CAPTURE_SOURCE,
        )
        session.disconnectedEvent.connect(disconnected)
        try:
            decoder.wrapper = _Inbound(original, observe)
            yield
            if failure:
                raise RuntimeError("paper callback capture incomplete") from failure
        finally:
            decoder.wrapper = original
            session.disconnectedEvent.disconnect(disconnected)
            if stopped_by is None and not verified():
                stop("identity_lost")
            record(
                "end",
                callback_capture_failed=failure is not None or stopped_by == "identity_lost",
                construction_verdict="unassessed",
            )
