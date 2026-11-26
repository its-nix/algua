"""Synthetic one-slot MES incubation. Run as a module from the repository root."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

import numpy as np
from scipy.special import logsumexp

from scripts.examples.futures_block_selection import BLOCK, interval, reserve_crossings

CELLS = (
    "ordinary",
    "forced",
    "dependent",
    "variance",
    "combined",
    "adaptive",
    "near",
    "weak",
    "concentrated",
    "decay",
    "rare_loss",
    "heavy",
    "gap",
    "sparse",
    "mismatch",
)
STRESSES = (
    "forced",
    "dependent",
    "variance",
    "combined",
    "heavy",
    "gap",
    "sparse",
    "mismatch",
    "rare_loss",
)
ALTERNATIVES = ("weak", "concentrated", "decay")
PAIRED = ("forced", "dependent", "variance", "combined")
H = 1000
NEVER = H + 1
COST = 3.70
OVERHEAD = 7.50


def rng_for(seed, cell, family, partition, purpose):
    group = "forced" if cell in PAIRED else cell
    return np.random.default_rng([seed, CELLS.index(group), family, partition, purpose])


def panel(seed, cell, family, partition, days, rows=8, forward=False):
    """Return fillability, terminal P&L after variable costs, and intermediate gross dip."""

    def rng(purpose):
        return rng_for(seed, cell, family, partition, purpose)

    p = 0.4 if cell == "sparse" else 0.8
    fills = rng(0).random(days) < p
    if cell == "mismatch":
        fills &= rng(1).random(days) >= 0.1

    def correlated(n, purpose):
        return (
            rng(purpose).normal(size=(n, 1)) + rng(purpose + 1).normal(size=(n, rows))
        ) / np.sqrt(2)

    noise = correlated(days, 2)
    if cell in ("dependent", "combined"):
        factors = correlated(days // BLOCK, 4)
        noise = (noise + factors.repeat(BLOCK, axis=0)) / np.sqrt(2)
    if cell == "heavy":
        noise /= np.sqrt(rng(6).chisquare(3, size=(days, 1)))
    pnl = noise * (75 if cell in ("variance", "combined") else 50)
    pnl += (OVERHEAD - int(cell == "near")) / p
    if cell in ("weak", "decay"):
        end = 125 if cell == "decay" and forward else days
        pnl[:end, 0] += 8 / p
    elif cell == "concentrated":
        pnl[:, 0] += (rng(7).random(days) < 0.01) * 800 / p
    elif cell == "rare_loss":
        pnl += (8 - 4000 * (rng(7).random((days, rows)) < 0.002)) / p
    dip = np.full(days, -15.0)
    if cell == "gap":
        dip -= 300 * (rng(8).random(days) < 0.01)
    return fills, pnl * fills[:, None], dip


def stable(net):
    """Columns are standalone rows or a frozen allocated desk. All scheduled days count."""
    n = len(net)
    if n < 100 or not np.isfinite(net).all():
        return np.zeros(net.shape[1], bool), np.zeros(net.shape[1], bool)
    cut = n - int(np.ceil(n * 0.05))
    deletion = np.partition(net, cut, axis=0)[:cut].sum(axis=0) > 0
    quarters = np.add.reduceat(net, np.arange(0, n, 63), axis=0)
    chronological = np.array([part.sum(axis=0) for part in np.array_split(net, 4)])
    passed = (
        deletion & (net.sum(axis=0) > quarters.max(axis=0)) & ((chronological > 0).sum(axis=0) >= 3)
    )
    return passed, deletion


def significant(values):
    blocks = values.reshape(-1, BLOCK, values.shape[-1]).sum(axis=1)
    return blocks.mean(axis=0) > 1.644853627 * blocks.std(axis=0, ddof=1) / np.sqrt(len(blocks))


def screen(seed, cell, family, partition=1, bias=0, bootstrap=False):
    active, profit, _ = panel(seed, cell, family, partition, 500)
    # Same entry/fill schedule. Independent zero-entry-edge controls under the null fixture.
    control = OVERHEAD / (0.4 if cell == "sparse" else 0.8) + 50 * rng_for(
        seed, cell, family, partition, 10
    ).normal(size=profit.shape)
    controls = active[:, None] * control - bias
    net = profit - OVERHEAD
    passed, deletion = stable(net)
    absolute, paired = significant(net), significant(profit - controls)
    if bootstrap:
        draws = rng_for(seed, cell, family, partition, 11).integers(100, size=(399, 100))
        # Identical resamples for the paired differences, absolute P&L and all rows.
        weights = np.zeros((399, 100))
        np.add.at(weights, (np.arange(399)[:, None], draws), 1)

        def positive(values):
            blocks = values.reshape(100, BLOCK, 8).sum(axis=1)
            return np.quantile(weights @ blocks, 0.05, axis=0) > 0

        absolute, paired = positive(net), positive(profit - controls)
    return passed & absolute & paired & (active.sum() >= 100), deletion, absolute, paired


# Midpoint quadrature in prior quantiles, including scale uncertainty.
@cache
def prior_grid():
    from scipy.stats import norm, t

    train_sd = np.sqrt(5 * (0.8 * 50**2 + 0.8 * 0.2 * (OVERHEAD / 0.8) ** 2))
    mu = train_sd / 5 * norm.ppf((np.arange(32) + 0.5) / 32)
    sigma = train_sd * t.ppf(0.5 + 0.5 * (np.arange(16) + 0.5) / 16, 4)
    return mu, sigma


def posterior(blocks):
    mu, sigma = prior_grid()
    residual = (blocks[:, None, None] - mu[None, :, None]) / sigma
    weights = (-2.5 * np.log1p(residual**2 / 4) - np.log(sigma)).cumsum(axis=0)
    return np.exp(logsumexp(weights[:, 16:], axis=(1, 2)) - logsumexp(weights, axis=(1, 2)))


def decisions(profit, fills, dip, start, index, forecast_ok):
    """Return effective sessions, counting evidence only after the freeze."""
    # An unrecovered observation invalidates every later prefix for this identity.
    unknown = np.flatnonzero(~(np.isfinite(profit) & np.isfinite(fills) & np.isfinite(dip)))
    end = (unknown[0] if len(unknown) else len(profit)) // BLOCK * BLOCK
    if end < 20 * BLOCK or not forecast_ok:
        return NEVER, NEVER
    profit, fills, dip = profit[:end], fills[:end], dip[:end]
    curve, last = paper_account(profit, fills, dip)
    stressed, _ = paper_account(profit - 2.5 * fills, fills, dip - 1.25, entry_cost=COST + 1.25)
    net = curve - OVERHEAD
    blocks = net.reshape(-1, BLOCK).sum(axis=1)
    effective = start + BLOCK * (1 + np.arange(len(blocks))) + 1
    stress = (stressed - OVERHEAD).reshape(-1, BLOCK).sum(axis=1).cumsum()
    valid = (
        (effective <= start + last)
        & (effective <= H)
        & (np.arange(len(blocks)) >= 19)
        & (stress > 0)
    )
    if not valid.any():
        return NEVER, NEVER
    valid &= posterior(blocks) >= 0.95
    pilot = int(effective[valid][0]) if valid.any() else NEVER
    cross = valid & reserve_crossings(blocks, index)
    return pilot, int(effective[cross][0]) if cross.any() else NEVER


def account(fills, profit, dip, *, initial_dd=0.0, tight=True):
    """Batched independent accounts. Input P&L already reserves the full round trip."""
    n, days = fills.shape
    equity = np.zeros(n)
    peak = np.full(n, float(initial_dd))
    halted = np.zeros(n, bool)
    dd = peak.copy()
    first = np.zeros(n, int)
    hits = np.zeros(n, bool)
    halt_day = np.full(n, NEVER)
    overshoot = np.zeros(n)
    count = np.zeros(n, int)
    for d in range(days):
        enter = fills[:, d] & ~halted & (peak - equity + 100 <= 1500)
        if tight:
            enter &= equity - 100 >= -600
        count += enter
        opening = equity.copy()
        for change in (-COST, dip[:, d] - COST, profit[:, d]):
            equity = np.where(enter, opening + change, equity)
            peak = np.maximum(peak, equity)
            loss = np.stack((opening - equity - 400, -equity - 600, peak - equity - 1500))
            if not tight:
                loss[:2] = -np.inf
            breached = (loss >= 0) & enter
            stop = breached.any(axis=0)
            # Simultaneous bindings: report the tightest (largest excess).
            bind = stop & (first == 0)
            first[bind] = 1 + np.argmax(loss[:, bind], axis=0)
            equity -= 5 * stop
            overshoot[bind] = loss[:, bind].max(axis=0) + 5
            dd = np.maximum(dd, peak - equity)
            hits |= dd >= 1500
            halted |= breached[1] | (dd >= 1500) | (tight & (equity <= -600))
            halt_day = np.where(halted & (halt_day == NEVER), d + 1, halt_day)
            enter &= ~stop
    return equity, count, dd, first, overshoot, hits, halt_day


def forecast(seed):
    results = {}
    for cell in STRESSES:
        for dd in (0, 750):
            for tight in (True, False):
                key = f"{cell}/dd{dd}/{'all' if tight else 'peak'}"
                results[key] = []
                for partition in (30, 31):
                    # Independent continuations, flat positions, aligned five-day origins.
                    fills, profit, dip = panel(seed, cell, 0, partition, 20 * 20000, rows=1)
                    arrays = [v.reshape(-1, 20) for v in (fills, profit, dip)]
                    crossed = account(*arrays, initial_dd=dd, tight=tight)[5]
                    results[key].append(dict(n=len(crossed), **interval(crossed)))
    return results


def trial(seed, cell, family, forecast_ok, screen_result=None, trace=None):
    raw, deletion, _, _ = screen(seed, cell, family) if screen_result is None else screen_result
    passed = np.ones(8, bool) if cell in (*STRESSES[:-1], "adaptive") else raw
    row = dict(
        screen=int(passed[0]),
        raw=int(raw.sum()),
        passed=int(passed.sum()),
        deletion_fail=int(not deletion[0]),
        qualified=0,
        formed=0,
        index2=0,
        leader=-1,
        pilot=NEVER,
        scale=NEVER,
        later=NEVER,
        paper=0.0,
        dollars=-H * OVERHEAD,
        fills=0,
        conflicts=0,
        dd=0.0,
        first=0,
        overshoot=0.0,
        halt=NEVER,
        lockout=NEVER,
        first_fill=NEVER,
        standalone=0.0,
        survivors=0,
        screen_mask=int(np.dot(passed, 1 << np.arange(8))),
    )
    if not passed.any():
        return row
    fills, profit, dip = panel(seed, cell, family, 2, H, forward=True)
    if trace is not None:
        trace.update(standalone_net=profit - OVERHEAD, fillable=fills, intermediate_gross=dip)
    net = profit[:150] - OVERHEAD
    eligible = passed & stable(net)[0] & (fills[:150].sum() >= 100)
    row["qualified"] = int(eligible.sum())
    if not eligible.any():
        return row
    leader = int(np.flatnonzero(eligible)[0])
    allocated, _ = paper_account(profit[:150, leader], fills[:150], dip[:150])
    stressed, _ = paper_account(
        profit[:150, leader] - 2.5 * fills[:150],
        fills[:150],
        dip[:150] - 1.25,
        entry_cost=COST + 1.25,
    )
    if not stable((allocated - OVERHEAD)[:, None])[0][0] or stressed.mean() <= OVERHEAD:
        return row
    row.update(
        formed=1,
        leader=leader,
        survivors=int(np.dot(eligible, 1 << np.arange(8))),
        standalone=float(profit[:, eligible].sum()),
    )
    end = 400 if cell == "adaptive" else H
    row["paper"] = float(profit[150:end, leader].sum() - OVERHEAD * (end - 150))
    pilot, scale = decisions(
        profit[150:end, leader], fills[150:end], dip[150:end], 150, 1, forecast_ok
    )
    if cell == "weak" and leader == 0:
        row["later"] = decisions(profit[150:, leader], fills[150:], dip[150:], 150, 8, forecast_ok)[
            1
        ]
    pnl = profit[:, leader].copy()
    multiplicity = np.full(H, eligible.sum() - 1)
    execute = np.arange(1, H + 1) >= pilot
    if cell == "adaptive":
        if scale <= end:
            # An account stopped before the nominal paper crossing never scaled.
            active_days = np.flatnonzero((execute & fills)[: scale - 1])
            *_, halt, _, lockout = replay_active(active_days, pnl, dip, multiplicity)
            if min(halt, lockout) < scale:
                scale = NEVER
        if scale > end:
            scale = NEVER
            execute[end:] = False
            if pilot > end:
                pilot = NEVER
            member = np.argmax(np.where(eligible, profit[150:end].sum(axis=0), -np.inf))
            row["index2"] = 1
            fresh_pilot, scale = decisions(
                profit[end:, member],
                fills[end:],
                dip[end:],
                end,
                2,
                forecast_ok and not (execute & fills).any(),
            )
            execute |= np.arange(1, H + 1) >= fresh_pilot
            pilot = min(pilot, fresh_pilot)
            pnl[end:] = profit[end:, member]
            multiplicity[end:] = 0
        row["paper"] += float(pnl[end:].sum() - OVERHEAD * (H - end))
    executed = np.zeros(H) if trace is not None else None
    if trace is not None:
        trace.update(
            continuous_desk_net=pnl[150:] - OVERHEAD,
            pilot_enabled=execute,
            competing_proposals=multiplicity,
            executed_before_overhead=executed,
        )
    if pilot <= H:
        active = execute & fills
        # Scalar replay skips idle days; session indices are restored after liquidation.
        equity, count, dd, first, overshoot, halt, conflicts, lockout = replay_active(
            np.flatnonzero(active), pnl, dip, multiplicity, executed
        )
        row.update(
            dollars=equity - OVERHEAD * H,
            fills=count,
            dd=dd,
            first=first,
            overshoot=overshoot,
            halt=halt,
            conflicts=conflicts,
            lockout=lockout,
            first_fill=int(np.flatnonzero(active)[0]) + 1 if active.any() else NEVER,
        )
        if min(halt, lockout) < scale:
            scale = NEVER
        if min(halt, lockout) < row["later"]:
            row["later"] = NEVER
    row.update(pilot=pilot, scale=scale)
    return row


def paper_account(profit, fills, dip, entry_cost=COST):
    curve = np.zeros(len(fills))
    *_, halt, _, lockout = replay_active(
        np.flatnonzero(fills), profit, dip, None, curve, entry_cost
    )
    return curve, min(halt, lockout)


def replay_active(days, pnl, dip, multiplicity, curve=None, entry_cost=COST):
    equity = peak = dd = overshoot = 0.0
    count = first = conflicts = 0
    for d in days:
        count += 1
        if multiplicity is not None:
            conflicts += int(multiplicity[d])
        opening = equity
        for change in (-entry_cost, dip[d] - entry_cost, pnl[d]):
            equity = opening + change
            peak = max(equity, peak)
            excess = (opening - equity - 400, -equity - 600, peak - equity - 1500)
            if max(excess) >= 0:
                equity -= 5
                if not first:
                    first = 1 + int(np.argmax(excess))
                    overshoot = max(excess) + 5
                dd = max(dd, peak - equity)
                if equity <= -600 or dd >= 1500:
                    if curve is not None:
                        curve[d] = equity - opening
                    return equity, count, dd, first, overshoot, d + 1, conflicts, NEVER
                break
            dd = max(dd, peak - equity)
        if curve is not None:
            curve[d] = equity - opening
        if peak - equity + 100 > 1500 or equity - 100 < -600:
            return equity, count, dd, first, overshoot, NEVER, conflicts, d + 1
    return equity, count, dd, first, overshoot, NEVER, conflicts, NEVER


def run_cell(args):
    seed, cell, n, forecast_ok, directory = args
    rows = [trial(seed, cell, i, forecast_ok) for i in range(n)]
    np.savez_compressed(
        directory / f"{seed}-{cell}.npz",
        **{key: np.array([r[key] for r in rows]) for key in rows[0]},
    )
    return f"{seed} {cell} {n}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--families", type=int, default=10000)
    args = parser.parse_args()
    if args.families < 1 or args.workers < 1:
        parser.error("use a positive family count and worker count")
    args.directory.mkdir(exist_ok=True, parents=True)
    jobs: list[tuple[int, str, int, bool, Path]] = []
    for seed in (261127, 261128):
        risk = forecast(seed)
        (args.directory / f"{seed}-risk.json").write_text(json.dumps(risk))
        ok = all(risk[f"{cell}/dd0/all"][0]["upper_one_sided95"] <= 0.05 for cell in STRESSES)
        jobs.extend((seed, cell, args.families, ok, args.directory) for cell in CELLS)
    with ProcessPoolExecutor(args.workers) as pool:
        for result in pool.map(run_cell, jobs):
            print(result, flush=True)
