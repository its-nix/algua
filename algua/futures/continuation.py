"""H4 synthetic research recipe. Money in the calculations is integer USD cents."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, time
from math import ceil
from pathlib import Path
from statistics import StatisticsError, correlation, median
from typing import Any
from zoneinfo import ZoneInfo

from algua.futures.continuation_pin import verified_fixture
from algua.futures.market import MES_TICK_SIZE, MinuteBar
from algua.futures.prices import PartitionDates, PriceFixture
from algua.futures.proposal import Proposal
from algua.futures.simulator import VERSION, Episode, simulate

SEED = 74031
SLOTS = (30, 120, 240)  # elapsed cash-session minutes; regular sessions only
EXPECTED_SESSIONS = tuple(
    (date(year, month, day), partition)
    for year, partition in ((2023, "train"), (2024, "validation"))
    for month in (1, 4, 7, 10)
    for day in (10, 11)
)
CT = ZoneInfo("America/Chicago")


def wire(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(obj: object) -> str:
    return hashlib.sha256(wire(obj)).hexdigest()


@dataclass(frozen=True)
class Policy:
    band_ticks: int = 10
    stop_ticks: int = 20
    target_ticks: int = 30
    loss_limit_cents: int = 0  # zero disables the daily stop


def neighbours(policy: Policy) -> list[Policy]:
    return [
        replace(policy, **{name: value * percent // 100})
        for name, value in asdict(policy).items()
        if value
        for percent in (80, 120)
    ]


def similarity(left: list[int], right: list[int]) -> float | None:
    try:
        return correlation(left, right)
    except StatisticsError:
        return None


def deletion(pnl: dict[date, int]) -> str:
    days = sorted(pnl)
    quarters = {(day.year, (day.month - 1) // 3) for day in days}
    if len(quarters) < 4:
        return "insufficient"
    values = [pnl[day] for day in days]
    total = sum(values)
    robust = total > sum(sorted(values, reverse=True)[: ceil(len(days) * 0.05)])
    for year, quarter in quarters:
        robust &= total > sum(
            pnl[d] for d in days if (d.year, (d.month - 1) // 3) == (year, quarter)
        )
    blocks = [sum(values[len(days) * i // 4 : len(days) * (i + 1) // 4]) for i in range(4)]
    return "pass" if robust and sum(x > 0 for x in blocks) >= 3 else "fail"


def placebo_passes(paired_differences: list[int]) -> bool:
    # On the stationary fixture either timestamp has exactly the same H3 economics.
    return bool(paired_differences) and all(x == 0 for x in paired_differences)


def ticks(bar: MinuteBar) -> int:
    return int(bar.close / MES_TICK_SIZE)


def replay(row: str, bars: Sequence[MinuteBar], i: int, side: int, p: Policy) -> Episode:
    bar = bars[i]
    entry = ticks(bar)
    proposal = Proposal(
        bar.end.isoformat(),
        bar.contract.symbol,
        "long" if side > 0 else "short",
        entry,
        entry - side * p.stop_ticks,
        entry + side * p.target_ticks,
    )
    return simulate(row, proposal, bar, bars[i + 1 :])


def inspect_fixture(f: PriceFixture, split: PartitionDates) -> tuple[date, str]:
    meta = f.snapshot.metadata.source_metadata
    if not meta or "input_sha256" not in meta:
        raise ValueError("missing H2 provenance")
    day = date.fromisoformat(meta["trade_date"])
    part = split.partition(day)
    if part not in ("train", "validation") or meta["partition"] != part:
        raise ValueError("only declared research partitions allowed")
    if meta["partition_dates"] != "/".join(d.isoformat() for d in asdict(split).values()):
        raise ValueError("partition boundaries differ")
    if meta["evidence"] != "synthetic_fixture":
        raise ValueError("synthetic fixtures required")
    bars = f.bars
    start = datetime.combine(day, time(8, 30), CT)
    if (
        not bars
        or bars[0].start != start
        or bars[-1].end != bars[0].session.flat_check
        or bars[-1].end.astimezone(CT).time() != time(15)
        or any(
            b.session != bars[0].session
            or b.contract != b.session.contract
            or b.session.trade_date != day
            or not b.volume
            for b in bars
        )
        or any(a.end != b.start for a, b in zip(bars, bars[1:], strict=False))
    ):
        raise ValueError("requires a complete traded regular cash session on selected outright")
    return day, part


def matched_replay(
    row: str, peer: Sequence[MinuteBar], i: int, side: int, policy: Policy
) -> Episode:
    return replay(row + "/random", peer, i, side, policy)


def placebo(bars: tuple[MinuteBar, ...], policy: Policy) -> bool:
    # Stationary traded path, both sides and all slots: identical fees and timed exits.
    price = bars[0].open
    neutral = tuple(
        replace(b, open=price, close=price, high=price + MES_TICK_SIZE, low=price - MES_TICK_SIZE)
        for b in bars
    )
    differences = []
    for elapsed in SLOTS:
        for side in (-1, 1):
            i = elapsed - 1
            actual = replay("placebo", neutral, i, side, policy)
            control = matched_replay("placebo", neutral, i, side, policy)
            differences.append(int((actual.net_dollars - control.net_dollars) * 100))
            if actual.outcome != "force_flat" or actual.net_dollars * 100 != -245:
                return False
    return placebo_passes(differences)


def session_result(
    row: str, bars: tuple[MinuteBar, ...], peer: tuple[MinuteBar, ...], policy: Policy
) -> dict[str, Any]:
    opening = int(bars[0].open / MES_TICK_SIZE)
    net = control = fills = 0
    available = bars[0].start
    signals = []
    regimes: dict[str, int] = {}
    attempts = []
    for elapsed in SLOTS:
        i = elapsed - 1
        decision = bars[i]
        move = ticks(decision) - opening
        side = (1 if move > 0 else -1) if abs(move) >= policy.band_ticks else 0
        stopped = bool(policy.loss_limit_cents and net <= -policy.loss_limit_cents)
        admitted = side if decision.end >= available and not stopped else 0
        signals.append(admitted)
        if not admitted:
            continue
        actual = replay(row, bars, i, side, policy)
        baseline = matched_replay(row, peer, i, side, policy)
        available = actual.terminal_at
        cents = int(actual.net_dollars * 100)
        net += cents
        control += int(baseline.net_dollars * 100)
        fills += int(actual.entry is not None)
        prior = bars[: i + 1]
        width = (max(b.high for b in prior) - min(b.low for b in prior)) / MES_TICK_SIZE
        for tag in (
            "wide" if width >= 40 else "narrow",
            "up" if move > 0 else "down",
            "early" if elapsed <= 120 else "late",
        ):
            regimes[tag] = regimes.get(tag, 0) + cents
        attempts.append(
            dict(
                decision=decision.end.isoformat(),
                side=side,
                control_decision=baseline.decision_close.isoformat(),
                outcome=actual.outcome,
                control_outcome=baseline.outcome,
                net_cents=cents,
                control_cents=int(baseline.net_dollars * 100),
            )
        )
    return dict(
        net_cents=net,
        control_cents=control,
        fills=fills,
        signals=signals,
        information_units=int(fills > 0),
        regimes=regimes,
        attempts=attempts,
    )


def evaluate(fixtures: Sequence[PriceFixture], split: PartitionDates) -> list[dict[str, Any]]:
    """Trusted synthetic smoke with direct outputs from H2 (no store discovery)."""
    inventory = sorted(((*inspect_fixture(f, split), f) for f in fixtures), key=lambda x: x[0])
    if tuple((d, part) for d, part, _ in inventory) != EXPECTED_SESSIONS:
        raise ValueError("batch must contain each declared H4 session once in its partition")
    inventory = [(day, part, verified_fixture(f)) for day, part, f in inventory]
    # A seeded cycle gives each day a different control day without oversampling any day.
    peers = {}
    for part in ("train", "validation"):
        group = sorted(
            (f for _, label, f in inventory if label == part),
            key=lambda f: digest([SEED, f.bars[0].session.trade_date.isoformat()]),
        )
        if len(group) < 2:
            raise ValueError("matched controls require two sessions per research partition")
        for f, peer in zip(group, group[1:] + group[:1], strict=True):
            peers[f.bars[0].session.trade_date] = peer.bars
    bases = [Policy(), Policy(loss_limit_cents=2500)]
    lineage = [
        dict(
            day=d.isoformat(),
            partition=s,
            snapshot=f.snapshot.snapshot_id,
            input_sha256=(f.snapshot.metadata.source_metadata or {})["input_sha256"],
        )
        for d, s, f in inventory
    ]
    rows: dict[Policy, dict[str, Any]] = {}
    code_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    for policy in dict.fromkeys(p for base in bases for p in [base, *neighbours(base)]):
        recipe = dict(
            schema="h4-continuation-fixture-v1",
            evidence="synthetic_research_only",
            real_performance="unmeasured",
            source="PRD §13, 2026-11-26; Zarattini/Aziz/Barbon 2024",
            source_class="agent-originated adaptation",
            recipe_sha256=code_hash,
            mechanism="directional demand persists after a large move from the cash open",
            horizon="intraday",
            model="gpt-6.2-astra",
            seed=SEED,
            simulator=VERSION,
            policy=asdict(policy),
            contracts=1,
            slots=SLOTS,
            signal="cash-open to closed-minute continuation; limit at decision close",
            exit="fixed bracket then H3 timed exit",
            expected_sessions=[(d.isoformat(), part) for d, part in EXPECTED_SESSIONS],
            data=lineage,
            partitions=[d.isoformat() for d in asdict(split).values()],
        )
        key = digest(recipe)
        if not placebo(inventory[0][2].bars, policy):
            raise ValueError("biased matched control on stationary placebo")
        sessions = {
            d.isoformat(): session_result(key, f.bars, peers[d], policy) for d, _, f in inventory
        }
        reports = {}
        for part in ("train", "validation"):
            subset = {d: sessions[d.isoformat()] for d, s, _ in inventory if s == part}
            pnl = {d: result["net_cents"] for d, result in subset.items()}
            reports[part] = dict(
                net_cents=sum(pnl.values()),
                excess_cents=sum(x["net_cents"] - x["control_cents"] for x in subset.values()),
                deletion=deletion(pnl),
                regimes={
                    tag: deletion(
                        {d: x["regimes"][tag] for d, x in subset.items() if tag in x["regimes"]}
                    )
                    for tag in ("wide", "narrow", "up", "down", "early", "late")
                },
            )
        rows[policy] = dict(
            row_id=key, recipe=recipe, sessions=sessions, partitions=reports, matched_placebo="pass"
        )
    for base in bases:
        for part, report in rows[base]["partitions"].items():
            totals = [rows[n]["partitions"][part]["net_cents"] for n in neighbours(base)]
            report["plateau"] = (
                sum(v > 0 for v in totals) >= 0.8 * len(totals)
                and median(totals) >= 0.5 * report["net_cents"]
            )
            report["neighbours"] = [rows[n]["row_id"] for n in neighbours(base)]
    reference = rows[bases[0]]

    def training_signals(row: dict[str, Any]) -> list[int]:
        return [
            v
            for d, s, _ in inventory
            if s == "train"
            for v in row["sessions"][d.isoformat()]["signals"]
        ]

    for row in rows.values():
        r = similarity(training_signals(reference), training_signals(row))
        row["similarity_to_base"] = dict(
            correlation=r, flagged=None if r is None else abs(r) >= 0.8
        )
    return list(rows.values())
