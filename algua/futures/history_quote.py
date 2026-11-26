"""Read-only Databento metadata estimates for explicit dated MES sessions."""

import csv
import json
from base64 import b64encode
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from http.client import HTTPSConnection
from itertools import pairwise
from pathlib import Path
from urllib.parse import urlencode

from algua.data.mes_history import dated_symbols
from algua.futures.market import _CHICAGO, MarketSession, MESContract, _minute

QUOTE_FIELDS = (
    "trade_date",
    "opens_at",
    "closes_at",
    "symbol",
    "expiry",
    "roll_date",
    "raw_symbol",
)
LEDGER_COVERAGE = "supplied_intervals_only"


@dataclass(frozen=True)
class _QuoteInterval:
    trade_date: date
    opens_at: datetime
    closes_at: datetime
    contract: MESContract
    raw_symbol: str
    source: str


def _sessions(path: Path) -> list[_QuoteInterval]:
    intervals = []
    identities: dict[date, tuple[MESContract, str]] = {}
    utc_aliases: dict[tuple[str, date], str] = {}
    contracts: dict[str, MESContract] = {}
    last_close: dict[date, date] = {}
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = csv.DictReader(stream, strict=True)
        fields = rows.fieldnames or []
        sourced = "source" in fields
        scoped = "coverage" in fields
        expected = set(QUOTE_FIELDS)
        if sourced or scoped:
            expected.add("source")
        if scoped:
            expected.add("coverage")
        if set(fields) != expected or len(fields) != len(expected):
            raise ValueError(f"session CSV requires columns {sorted(expected)}")
        for row in rows:
            if None in row or not all(row.values()):
                raise ValueError("incomplete session CSV row")
            contract = MESContract(
                row["symbol"],
                date.fromisoformat(row["expiry"]),
                date.fromisoformat(row["roll_date"]),
            )
            day = date.fromisoformat(row["trade_date"])
            start = _minute(datetime.fromisoformat(row["opens_at"]))
            end = _minute(datetime.fromisoformat(row["closes_at"]))
            source = row.get("source", "").strip()
            close_day = end.astimezone(_CHICAGO).date()
            if sourced:
                if not source:
                    raise ValueError("each interval requires a source reference")
                if not timedelta(0) < end - start <= timedelta(days=1) or close_day > day:
                    raise ValueError("invalid tradable interval for exchange trade date")
                if day >= contract.roll_date:
                    raise ValueError("contract is ineligible on or after its roll date")
            else:
                # Preserve the original single-session CSV contract.
                MarketSession(day, start, end, contract)
                if day in identities:
                    raise ValueError("duplicate exchange trade date requires sourced intervals")

            raw = row["raw_symbol"]
            if raw not in dated_symbols(contract.contract_month):
                raise ValueError("raw_symbol must match the dated MES outright")
            if contract.expiry.year - day.year >= 10:
                raise ValueError("delivery decade inconsistent with exchange trade date")
            if contracts.setdefault(contract.symbol, contract) != contract:
                raise ValueError("conflicting expiry or roll date for one MES symbol")
            identity = (contract, "" if scoped else raw)
            if scoped:
                if row["coverage"] != LEDGER_COVERAGE:
                    raise ValueError("unsupported quote coverage")
                utc_day = start.date()
                while utc_day <= (end - timedelta(microseconds=1)).date():
                    if utc_aliases.setdefault((contract.symbol, utc_day), raw) != raw:
                        raise ValueError("conflicting raw symbols on one UTC date")
                    utc_day += timedelta(days=1)
            if identities.setdefault(day, identity) != identity:
                raise ValueError("one dated contract and raw_symbol required per trade date")
            last_close[day] = max(last_close.get(day, close_day), close_day)
            intervals.append(_QuoteInterval(day, start, end, contract, raw, source))
    if not intervals:
        raise ValueError("session CSV is empty")
    if any(close != day for day, close in last_close.items()):
        raise ValueError("final interval must close on the exchange trade date")
    intervals.sort(key=lambda interval: interval.opens_at)
    for earlier, later in pairwise(intervals):
        if later.opens_at < earlier.closes_at:
            raise ValueError("overlapping tradable intervals")
        if later.trade_date < earlier.trade_date:
            raise ValueError("trade dates out of order across tradable intervals")
    return intervals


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
    intervals = _sessions(path)
    if not key.strip():
        raise ValueError("set DATABENTO_API_KEY for read-only historical metadata")
    estimates = []
    total = Decimal(0)
    for session in intervals:
        query = dict(
            dataset="GLBX.MDP3",
            schema="ohlcv-1m",
            stype_in="raw_symbol",
            symbols=session.raw_symbol,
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
                **({"source": session.source} if session.source else {}),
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
        coverage=LEDGER_COVERAGE,
        frozen_window_estimated_usd=None,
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
