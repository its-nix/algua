"""Offline synthetic experiment for the five-session downside-reserve specification."""

import argparse
import json

import numpy as np
from scipy.stats import beta

SCENARIOS = (
    "zero",
    "near_zero",
    "five_day",
    "skew",
    "adaptive",
    "weak",
    "concentrated",
    "decay",
    "rare_loss",
    "heavy_tail",
    "persistent_regime",
    "boundary",
)
DAYS = 1000
ROWS = 8
BLOCK = 5
RESERVE = 5.0
FLOOR_LOSS = 500.0
BET = 0.0015


def reserve_crossings(blocks, index, reserve=RESERVE):
    """Conditional benchmark at each block end, along the final array axis."""
    scores = np.maximum(blocks, -FLOOR_LOSS) - reserve
    evidence = np.log1p(BET * scores).cumsum(axis=-1)
    return evidence >= np.log(index * (index + 1) / 0.05)


def first_look(net, index, reserve=RESERVE):
    """Completed blocks only. DAYS + 1 encodes no eligible crossing."""
    blocks = net.reshape(len(net), -1, BLOCK).sum(axis=2)
    days = BLOCK * np.arange(1, blocks.shape[1] + 1)
    crossed = reserve_crossings(blocks, index, reserve) & (days >= 100)
    return np.where(crossed.any(axis=1), days[crossed.argmax(axis=1)], DAYS + 1)


def interval(hits):
    k, n = int(np.sum(hits)), len(hits)
    return dict(
        count=k,
        rate=k / n,
        lower95=float(beta.ppf(0.025, k, n - k + 1)) if k else 0.0,
        upper95=float(beta.ppf(0.975, k + 1, n - k)) if k < n else 1.0,
        upper_one_sided95=float(beta.ppf(0.95, k + 1, n - k)) if k < n else 1.0,
    )


def experiment(name, trials, seed):
    rng = np.random.default_rng(np.random.SeedSequence([seed, SCENARIOS.index(name)]))
    summaries = []
    for start in range(0, trials, 64):
        count = min(64, trials - start)
        common = rng.standard_normal((count, DAYS))
        looks = []
        discovery = []
        continuations = []
        for row in range(ROWS):
            noise = 50 * (common + rng.standard_normal(common.shape)) / np.sqrt(2)
            if name == "five_day":
                noise += 37.5 * np.repeat(common[:, ::BLOCK], BLOCK, axis=1)
            if name == "skew":
                noise = 50 * (1 - rng.exponential(size=common.shape))
            if name == "heavy_tail":
                # One repeated t(3) block shock with session SD $25.
                shock = 25 * rng.standard_t(3, size=(count, DAYS // BLOCK)) / np.sqrt(3)
                noise = np.repeat(shock, BLOCK, axis=1)
            if name == "boundary":
                loss = rng.random((count, DAYS // BLOCK)) < 0.02
                noise = np.repeat(np.where(loss, -750, 750 * 0.02 / 0.98) / BLOCK, BLOCK, axis=1)
            if name == "persistent_regime":
                noise += 8 * np.sign(common[:, :1])
            gross = 7.5 + noise  # one executed trade, already net of variable costs
            if name == "near_zero":
                gross -= 0.25
            if row == 0:
                if name == "weak":
                    gross += 8
                elif name == "concentrated":
                    gross[:, ::100] += 800
                elif name == "decay":
                    gross[:, :125] += 8
            if name == "rare_loss":
                gross += 8
                gross[:, BLOCK - 1 :: BLOCK] -= 4000 * (rng.random((count, DAYS // BLOCK)) < 0.01)
            net = gross - 150 / 20
            looks.append(first_look(net, row + 1))
            if name == "adaptive":
                discovery.append(net[:, :100].sum(axis=1))
                continuations.append(net[:, 100:])
            if row == 0:
                equity = np.column_stack((np.zeros(count), net.cumsum(axis=1)))
                drawdown = (np.maximum.accumulate(equity, axis=1) - equity).max(axis=1)
                dollars = equity[:, -1]
                larger_reserve = first_look(net, 1, reserve=40)
                later_index = first_look(net, ROWS)
        if name == "adaptive":
            winner = np.argmax(discovery, axis=0)
            future = np.stack(continuations)[winner, np.arange(count)]
            looks.append(np.minimum(100 + first_look(future, ROWS + 1), DAYS + 1))
        summaries.append(
            np.column_stack(
                (np.min(looks, axis=0), looks[0], later_index, larger_reserve, dollars, drawdown)
            )
        )
    earliest, first, later, larger, dollars, drawdown = np.concatenate(summaries).T
    hit = first <= DAYS
    return dict(
        scenario=name,
        any_cross=interval(earliest <= DAYS),
        first_cross=interval(hit),
        same_path_index8=interval(later <= DAYS),
        first_with_40_dollar_reserve=interval(larger <= DAYS),
        median_hit_day=float(np.median(first[hit])) if hit.any() else None,
        mean_restricted_days=float(np.minimum(first, DAYS).mean()),
        median_max_drawdown=float(np.median(drawdown)),
        mean_dollars=float(dollars.mean()),
        dollars_mcse=float(dollars.std(ddof=1) / np.sqrt(trials)),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261127)
    parser.add_argument("--trials", type=int, default=10000)
    args = parser.parse_args()
    if args.trials < 2 or args.seed < 0:
        parser.error("use at least two trials and a nonnegative seed")
    print(
        json.dumps(
            dict(
                seed=args.seed,
                trials=args.trials,
                results=[experiment(name, args.trials, args.seed) for name in SCENARIOS],
            ),
            indent=2,
        )
    )
