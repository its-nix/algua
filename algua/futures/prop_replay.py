"""Replay a strategy's daily net P&L under a prop firm's rulebook (PRD §11, funnel spec §5.5).

A rulebook is data (``deploy/futures/prop_firms.yaml``). The replay starts a challenge on every
``stride``-th session of a historical daily series and walks forward session by session, with no
resampling, until the account passes, fails or the series ends (unresolved). A pass starts a
funded account on the next session, which races to its first payout under the funded rules. The
result is the pass and first-payout probabilities and the expected first payout net of the fee,
at each contract multiple. The PRD purchase bar halves the payout estimate and requires the result
to cover all fees twice.

Limits: daily P&L only. The end-of-day trailing drawdown is checked on closing balances, and a soft
daily loss limit caps the day's loss at the limit. Intraday paths below either are not seen, which
flatters strategies with deep intraday drawdowns. Costs scale with contracts because the input
already nets them per contract.
"""

from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any

import yaml

RULEBOOKS = Path(__file__).resolve().parents[2] / "deploy" / "futures" / "prop_firms.yaml"


@dataclass(frozen=True)
class Phase:
    target: float  # profit over the phase's start balance that ends it successfully
    max_loss: float  # drawdown allowance
    trailing: str  # "static" or "eod"
    lock: float | None  # the trailing threshold stops rising here (profit over start)
    daily_loss: float | None
    daily_loss_hard: bool  # True: breaching fails the account; False: the day stops at the limit
    best_day_share: float | None  # consistency: best day <= share x total profit when ending


@dataclass(frozen=True)
class Rulebook:
    name: str
    source: str
    checked: str
    fee: float
    max_micros: int
    challenge: Phase
    funded: Phase
    split: float
    payout_from: float  # funded profit over start below which nothing can be withdrawn (buffer)
    payout_cap: float | None


def load(path: Path = RULEBOOKS) -> dict[str, Rulebook]:
    raw = yaml.safe_load(path.read_text())
    out = {}
    for name, r in raw.items():
        phase = {k: Phase(**r[k]) for k in ("challenge", "funded")}
        out[name] = Rulebook(name=name, source=r["source"], checked=str(r["checked"]),
                             fee=r["fee"], max_micros=r["max_micros"], split=r["split"],
                             payout_from=r["payout_from"], payout_cap=r.get("payout_cap"),
                             **phase)
    return out


def run_phase(phase: Phase, pnl: list[float]) -> tuple[str, int, float]:
    """Walk one phase from the start of ``pnl``: (pass|fail|open, sessions used, final profit)."""
    profit = peak = best = 0.0
    for n, day in enumerate(pnl, start=1):
        if phase.daily_loss is not None and day <= -phase.daily_loss:
            if phase.daily_loss_hard:
                return "fail", n, profit + day
            day = -phase.daily_loss
        profit += day
        best = max(best, day)
        floor = peak - phase.max_loss if phase.trailing == "eod" else -phase.max_loss
        if phase.lock is not None:
            floor = min(floor, phase.lock)
        if profit <= floor:
            return "fail", n, profit
        peak = max(peak, profit)
        consistent = phase.best_day_share is None or best <= phase.best_day_share * profit
        if profit >= phase.target and consistent:
            return "pass", n, profit
    return "open", len(pnl), profit


def replay(book: Rulebook, daily_usd: list[float], micros: int, stride: int = 5) -> dict[str, Any]:
    """Challenge then first payout from every stride-th start, at ``micros`` x the 1-lot P&L."""
    pnl = [d * micros for d in daily_usd]
    outcomes, days, payouts = [], [], []
    for start in range(0, len(pnl), stride):
        state, n, _ = run_phase(book.challenge, pnl[start:])
        if state != "pass":
            outcomes.append(state)
            continue
        days.append(n)
        f_state, _, f_profit = run_phase(book.funded, pnl[start + n:])
        outcomes.append("paid" if f_state == "pass" else f"funded_{f_state}")
        if f_state == "pass":
            amount = book.split * max(f_profit - book.payout_from, 0.0)
            payouts.append(min(amount, book.payout_cap or amount))
    resolved = [o for o in outcomes if o not in ("open", "funded_open")]
    if not resolved:
        return {"micros": micros, "starts": len(outcomes), "resolved": 0}
    paid = sum(o == "paid" for o in resolved) / len(resolved)
    expected = paid * (sum(payouts) / len(payouts) if payouts else 0.0)
    return {
        "micros": micros, "starts": len(outcomes), "resolved": len(resolved),
        "pass_rate": round(sum(o != "fail" for o in resolved) / len(resolved), 3),
        "first_payout_rate": round(paid, 3),
        "median_sessions_to_pass": median(days) if days else None,
        "expected_first_payout": round(expected, 2),
        "expected_net_of_fee": round(expected - book.fee, 2),
        "meets_purchase_bar": expected / 2 >= 2 * book.fee,
    }


def best_size(book: Rulebook, daily_usd: list[float], stride: int = 5) -> dict[str, Any]:
    """Every contract multiple up to the firm's cap, with the one that maximizes expected net."""
    rows = [replay(book, daily_usd, k, stride) for k in range(1, book.max_micros + 1)]
    scored = [r for r in rows if r.get("resolved")]
    best = max(scored, key=lambda r: r["expected_net_of_fee"]) if scored else None
    return {"firm": book.name, "rules_checked": book.checked, "best": best, "sizes": rows}


def summarize(daily_cents: dict[str, int], stride: int = 5) -> dict[str, Any]:
    """Best contract multiple per firm for one daily series, without the per-size table."""
    usd = [daily_cents[d] / 100 for d in sorted(daily_cents)]
    return {name: best_size(book, usd, stride)["best"] for name, book in load().items()}
