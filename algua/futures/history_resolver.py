"""Decode and reconcile dated MES calendar-front and raw-symbol resolver intervals."""

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from typing import Any

from algua.data.mes_history import dated_symbols
from algua.futures.market import MESContract

_START = date(2019, 5, 5)  # UTC opening date of the launch session
_END = date(2026, 11, 26)


@dataclass(frozen=True, order=True)
class _Interval:
    start: date
    end: date
    value: str


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate resolver JSON key")
        result[key] = value
    return result


def _resolver(payload: bytes) -> dict[str, list[_Interval]]:
    data = json.loads(payload, object_pairs_hook=_unique_keys)
    if not isinstance(data, dict) or not isinstance(data.get("result"), dict):
        raise ValueError("missing resolver result")
    if data.get("not_found") != []:
        raise ValueError("missing or unresolved resolver symbols (not_found)")
    partial = data.get("partial")
    if not isinstance(partial, list) or any(
        not isinstance(key, str) or key not in data["result"] for key in partial
    ):
        raise ValueError("invalid resolver partial list")
    result = {}
    for key, records in data["result"].items():
        if not isinstance(records, list) or not records:
            raise ValueError("missing resolver intervals")
        segments = []
        for record in records:
            if not isinstance(record, dict) or not all(
                isinstance(record.get(k), str) for k in ("d0", "d1", "s")
            ):
                raise ValueError("resolver intervals require d0, d1 and s")
            start, end = (date.fromisoformat(record[k]) for k in ("d0", "d1"))
            if start >= end or end <= _START or start >= _END:
                raise ValueError("invalid resolver interval for the requested UTC window")
            segments.append(_Interval(max(start, _START), min(end, _END), record["s"]))
        segments.sort()
        if any(a.end > b.start for a, b in pairwise(segments)):
            raise ValueError("overlapping resolver intervals")
        result[key] = segments
    return result


def _mappings(
    contracts: list[MESContract],
    front: dict[str, list[_Interval]],
    raw: dict[str, list[_Interval]],
) -> dict[str, list[tuple[_Interval, str]]]:
    if set(front) != {"MES.c.0"}:
        raise ValueError("expected MES.c.0 calendar front")
    ids = {span.value for span in front["MES.c.0"]}
    if any(not re.fullmatch(r"[1-9][0-9]*", key) for key in ids) or ids != raw.keys():
        raise ValueError("instrument IDs must match across resolver outputs")
    aliases = {alias: c.symbol for c in contracts for alias in dated_symbols(c.contract_month)}
    by_contract = defaultdict(list)
    for key, history in raw.items():
        # GLBX reuses numeric IDs for unrelated instruments on disjoint dates.
        segments = [span for span in history if span.value in aliases]
        for span in history:
            if span.value not in aliases and any(
                f.value == key and f.start < span.end and span.start < f.end
                for f in front["MES.c.0"]
            ):
                raise ValueError("conflicting identities during calendar-front interval")
        symbols = {aliases.get(span.value) for span in segments}
        if len(symbols) != 1 or None in symbols:
            raise ValueError("unrecognized outright or conflicting identities for instrument ID")
        for span in segments:
            by_contract[aliases[span.value]].append((span, key))
    for contract in contracts:
        spans = by_contract[contract.symbol]
        if not spans:
            raise ValueError(f"missing resolver evidence for {contract.symbol}")
        spans.sort()
        if any(a.end > b.start for (a, _), (b, _) in pairwise(spans)):
            raise ValueError(f"overlapping instrument identities for {contract.symbol}")
    previous_expiry = _START
    expiry_by_symbol = {c.symbol: c.expiry for c in contracts}
    for f in front["MES.c.0"]:
        segments = [s for s in raw[f.value] if s.value in aliases]
        if not any(f.start < s.end and s.start < f.end for s in segments):
            raise ValueError("instrument has no dated calendar-front/raw overlap")
        symbol = aliases[segments[0].value]
        if any(
            key != f.value and f.start < s.end and s.start < f.end for s, key in by_contract[symbol]
        ):
            raise ValueError("calendar-front ID conflicts with dated raw mapping")
        expiry = expiry_by_symbol[symbol]
        if f.start > expiry or expiry < previous_expiry:
            raise ValueError("calendar front conflicts with delivery chronology")
        previous_expiry = expiry
    return by_contract


def _lookup(spans: list[tuple[_Interval, str]], day: date, symbol: str) -> tuple[_Interval, str]:
    for span, key in spans:
        if span.start <= day < span.end:
            return span, key
    raise ValueError(f"missing raw mapping for {symbol} on UTC {day}")
