"""Step 2's fixed rules: what a card must say, and the arithmetic its case must survive."""

import re
from collections.abc import Container
from math import inf
from typing import Any

from algua.funnel.score import TWO_R
from algua.markets.specs import TRADED

COSTS, DAYS = 3.0, 20  # the case: gain against cost, and trading days a year
CASE = "the case:"  # how the reason of an idea stopped by that arithmetic starts


def check_card(card: dict[str, Any], names: Container[str]) -> None:
    """ValueError with the reason when a card is not usable; ``names`` are taken."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,60}", card["name"]) or card["name"] in names:
        raise ValueError(f"{card['name']}: needs a new name of a-z, 0-9 and _")
    markets = card["markets"]
    if not markets or not set(markets) <= set(TRADED) or len(set(markets)) < len(markets):
        raise ValueError(f"markets must be among {list(TRADED)}, each once")
    numbers = [card[k] for k in ("stop_pct", "target_pct", "expected_gain_pct", "days_per_year")]
    if not all(type(x) in (int, float) and 0 < x < inf for x in numbers):
        raise ValueError("stop_pct, target_pct, expected_gain_pct and days_per_year "
                         "must be numbers above zero: the size if the cause is right")
    if card["target_pct"] < TWO_R * card["stop_pct"]:
        raise ValueError("target_pct must be at least twice stop_pct: every trade aims at least 2R")
    if card["regime"] not in (None, "calm", "wild"):
        raise ValueError('regime is null, "calm" or "wild"')
    if not all(str(card[k]).strip() for k in ("signal", "entry", "exit", "who_pays")):
        raise ValueError("signal, entry, exit and who_pays must be filled")


def too_small(card: dict[str, Any], facts: dict[str, Any]) -> str | None:
    """Why the case fails its arithmetic, or None."""
    gain = float(card["expected_gain_pct"])
    dear = [m for m in card["markets"] if gain < COSTS * facts[m]["cost"]]
    if dear:
        return (f"{CASE} expects {gain:g}% of a day's range per trade, under {COSTS:g} "
                f"times the cost in {', '.join(dear)}")
    if float(card["days_per_year"]) < DAYS:
        return f"{CASE} trades under {DAYS} days a year"
    return None
