"""Read-only Databento metadata estimates for explicit dated MES sessions."""

import csv
import json
from base64 import b64encode
from datetime import UTC, date, datetime
from decimal import Decimal
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlencode

from algua.data.mes_history import dated_symbols
from algua.futures.market import MarketSchedule, MarketSession, MESContract

_FIELDS = {"trade_date", "opens_at", "closes_at", "symbol", "expiry", "roll_date", "raw_symbol"}


def _sessions(path: Path) -> tuple[MarketSchedule, dict[date, str]]:
    sessions = []
    raw_symbols = {}
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = csv.DictReader(stream, strict=True)
        if set(rows.fieldnames or []) != _FIELDS or len(rows.fieldnames or []) != len(_FIELDS):
            raise ValueError(f"session CSV requires columns {sorted(_FIELDS)}")
        for row in rows:
            if None in row or not all(row.values()):
                raise ValueError("incomplete session CSV row")
            contract = MESContract(
                row["symbol"],
                date.fromisoformat(row["expiry"]),
                date.fromisoformat(row["roll_date"]),
            )
            session = MarketSession(
                date.fromisoformat(row["trade_date"]),
                datetime.fromisoformat(row["opens_at"]),
                datetime.fromisoformat(row["closes_at"]),
                contract,
            )
            # CME uses both one- and two-digit year suffixes. Keep the importer's
            # four-digit identity and exclude reuse of a raw symbol a decade later.
            if row["raw_symbol"] not in dated_symbols(contract.contract_month):
                raise ValueError("raw_symbol must match the dated MES outright")
            if contract.expiry.year - session.trade_date.year >= 10:
                raise ValueError("delivery decade inconsistent with exchange trade date")
            sessions.append(session)
            raw_symbols[session.trade_date] = row["raw_symbol"]
    if not sessions:
        raise ValueError("session CSV is empty")
    return MarketSchedule(sessions), raw_symbols


def _metadata(method: str, query: dict[str, str], key: str) -> int | Decimal:
    auth = b64encode((key + ":").encode()).decode("ascii")
    connection = HTTPSConnection("hist.databento.com", timeout=30)
    try:
        connection.request(
            "POST",
            f"/v0/metadata.{method}",
            body=urlencode(query),
            headers={
                "Authorization": f"Basic {auth}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Databento {method} returned HTTP {response.status}")
        if json.loads(response.getheader("X-Warning") or "[]"):
            raise ValueError(
                f"Databento warning for {query['symbols']} at {query['start']}; "
                "review this session before accepting a quote"
            )
        value = json.loads(response.read(), parse_float=Decimal)
    finally:
        connection.close()
    if type(value) not in (int, Decimal) or not Decimal(value).is_finite() or value < 0:
        raise ValueError(f"invalid Databento {method} response")
    return value


def quote_sessions(path: Path, key: str) -> dict[str, object]:
    schedule, raw_symbols = _sessions(path)
    if not key.strip():
        raise ValueError("set DATABENTO_API_KEY for read-only historical metadata")
    estimates = []
    total = Decimal(0)
    for session in schedule.sessions:
        query = dict(
            dataset="GLBX.MDP3",
            schema="ohlcv-1m",
            stype_in="raw_symbol",
            symbols=raw_symbols[session.trade_date],
            start=session.opens_at.isoformat(),
            end=session.closes_at.isoformat(),
        )
        count = _metadata("get_record_count", query, key)
        if type(count) is not int or count <= 0:
            raise ValueError(
                f"no positive record count for {session.contract.symbol} on {session.trade_date}"
            )
        cost = _metadata("get_cost", query, key)
        total += cost
        estimates.append(
            dict(
                **query,
                trade_date=session.trade_date.isoformat(),
                symbol=session.contract.symbol,
                contract_month=session.contract.contract_month,
                estimated_records=count,
                estimated_usd=str(cost),
            )
        )
    return dict(
        checked_at=datetime.now(UTC).isoformat(),
        sessions=estimates,
        estimated_usd=str(total),
        within_200_usd=total <= 200,
    )


if __name__ == "__main__":
    # The full operator CLI imports Linux process containment. This read-only
    # entry point also runs on an owner's macOS workstation.
    import os
    import sys

    try:
        if len(sys.argv) != 2:
            raise ValueError("supply one private session CSV path")
        result = quote_sessions(Path(sys.argv[1]), os.environ.get("DATABENTO_API_KEY", ""))
    except Exception as exc:
        code = "invalid_input" if isinstance(exc, (ValueError, csv.Error)) else "internal"
        if isinstance(exc, FileNotFoundError):
            code = "file_not_found"
        print(json.dumps({"ok": False, "error": str(exc), "code": code, "retryable": False}))
        sys.exit(1)
    print(json.dumps({"ok": True, **result}, indent=2))
