"""Version-one, single-contract MES proposal wire. All prices are counts of $0.25 ticks."""

import json
from dataclasses import dataclass

from algua.futures.market import MES_TICK_VALUE_CENTS

MAX_WIRE = 4096
_BASE = {"version", "episode", "contract", "side"}
_PRICES = {"entry_ticks", "stop_ticks", "target_ticks"}


@dataclass(frozen=True)
class EntryContext:
    """Trusted caller supplies the approved contract and a fresh episode for this request."""

    contract: str
    episode: str
    cap_cents: int

    def __post_init__(self) -> None:
        if not self.contract or not self.episode:
            raise ValueError("missing approved contract or episode")
        if type(self.cap_cents) is not int or self.cap_cents <= 0:
            raise ValueError("invalid member cap in cents")


@dataclass(frozen=True)
class Proposal:
    episode: str
    contract: str
    side: str
    entry_ticks: int | None = None
    stop_ticks: int | None = None
    target_ticks: int | None = None


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate proposal field")
    return obj


def validate(payload: bytes, context: EntryContext) -> Proposal:
    if len(payload) > MAX_WIRE:
        raise ValueError("proposal too large")
    obj = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
    if not isinstance(obj, dict) or type(obj.get("version")) is not int or obj["version"] != 1:
        raise ValueError("invalid proposal version")
    if obj.get("episode") != context.episode or obj.get("contract") != context.contract:
        raise ValueError("unexpected episode or contract")
    side = obj.get("side")
    if side == "flat" and set(obj) == _BASE:
        return Proposal(context.episode, context.contract, side)
    if side not in ("long", "short") or set(obj) != _BASE | _PRICES:
        raise ValueError("invalid entry proposal")
    if any(type(obj[k]) is not int or not 0 < obj[k] <= 2**31 - 1 for k in _PRICES):
        raise ValueError("invalid MES tick price")
    entry, stop, target = obj["entry_ticks"], obj["stop_ticks"], obj["target_ticks"]
    ordered = stop < entry < target if side == "long" else target < entry < stop
    if not ordered or abs(entry - stop) * MES_TICK_VALUE_CENTS > context.cap_cents:
        raise ValueError("invalid bracket or member risk")
    return Proposal(context.episode, context.contract, side, entry, stop, target)
