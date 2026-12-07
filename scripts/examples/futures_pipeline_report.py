"""Summarize pipeline trial files and run disjoint synthetic diagnostics."""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from scripts.examples.futures_block_selection import interval
from scripts.examples.futures_pipeline_fixtures import DecisionPath, outcomes
from scripts.examples.futures_pipeline_sim import (
    ALTERNATIVES,
    CELLS,
    NEVER,
    OVERHEAD,
    PAIRED,
    STRESSES,
    H,
    panel,
    replay_active,
    screen,
    trial,
)


def rate(mask):
    return {"n": len(mask), **interval(mask)} if len(mask) else {"n": 0, "count": 0}


def quantiles(x):
    return np.quantile(x, [0.1, 0.5, 0.9]).tolist() if len(x) else None


def mean_ci(x, seed):
    rng = np.random.default_rng(seed)
    values = [x[rng.integers(len(x), size=(50, len(x)))].mean(axis=1) for _ in range(20)]
    return [float(x.mean()), *np.quantile(np.concatenate(values), [0.025, 0.975]).tolist()]


def events(data, cell):
    designated = (data["leader"] == 0) & (cell in ALTERNATIVES)
    scaled = data["scale"] <= H
    true = designated & scaled & ((cell != "decay") | (data["scale"] < 126))
    return designated, scaled, true


def summary(data, cell, seed):
    designated, scaled, true = events(data, cell)
    screened = data["screen"] > 0
    formed = data["formed"] > 0
    pilot = data["pilot"] <= H
    dd = data["dd"]
    false = scaled & ~true
    r = {
        "families": len(scaled),
        "raw_screen_row_passes": int(data["raw"].sum()),
        "rows_sent_to_forward": int(data["passed"].sum()),
        "forward_eligible_rows": int(data["qualified"].sum()),
        "families_passing_any_screen": int((data["passed"] > 0).sum()),
        "formed": int(formed.sum()),
        "replacements": int(data["index2"].sum()),
        "pilots": int(pilot.sum()),
        "pilot_effective_day_q10_50_90": quantiles(data["pilot"][pilot]),
        "pilot_first_fill_day_q10_50_90": quantiles(data["first_fill"][data["fills"] > 0]),
        "false_scale": rate(false),
        "other_null_scales": int((scaled & ~designated).sum()),
        "designated_screen": int(screened.sum()),
        "designated_deletion_rejected": int(data["deletion_fail"].sum()),
        "dollars_mean_boot95": mean_ci(data["dollars"], seed),
        "dollars_q10_50_90": quantiles(data["dollars"]),
        "negative_dollars": rate(data["dollars"] < 0),
        "total_executed_fills": int(data["fills"].sum()),
        "total_conflicts": int(data["conflicts"].sum()),
        "idle_scheduled_sessions": int((H - data["fills"]).sum()),
        "pilot_halts": int((data["halt"] <= H).sum()),
        "pilot_preentry_lockouts": int((data["lockout"] <= H).sum()),
        "binding_counts_none_daily_pilot_peak": np.bincount(data["first"], minlength=4).tolist(),
        "first_binding_overshoot_q10_50_90": quantiles(data["overshoot"][data["first"] > 0]),
        "pilot_max_drawdown_q10_50_90": quantiles(dd[pilot]),
        "observed_desk_paper_mean_since_freeze": float(data["paper"][formed].mean())
        if formed.any()
        else None,
        "standalone_member_sum_before_overhead_mean_formed": (
            float(data["standalone"][formed].mean()) if formed.any() else None
        ),
        "row_screen_counts": [int(((data["screen_mask"] >> i) & 1).sum()) for i in range(8)],
        "row_formed_counts": [int(((data["survivors"] >> i) & 1).sum()) for i in range(8)],
    }
    if cell in ALTERNATIVES:
        paths = [
            DecisionPath(
                bool(s), int(t) if d and t <= H else None, 126 if cell == "decay" else None
            )
            for s, t, d in zip(screened, data["scale"], designated, strict=True)
        ]
        oracle = outcomes(paths, H)
        assert oracle["true_promotions"] == int(true.sum())
        wait = np.where(true, data["scale"], H)
        r.update(
            true_unconditional=rate(true),
            true_screen_conditional=rate(true[screened]),
            true_formed_conditional=rate(true[designated]),
            incidence={h: rate(true & (wait <= h)) for h in (100, 250, 500, H)},
            true_event_q10_50_90=quantiles(wait[true]),
            population_median_by_H=float(np.median(wait)) if true.mean() >= 0.5 else None,
            restricted_wait_boot95=mean_ci(wait, seed),
        )
        if cell == "decay":
            post = designated & false
            r.update(
                post_decay_all=rate(post),
                post_decay_under_observation=rate(post[screened]),
                formed_at_decay=0,
                post_decay_already_formed=rate(np.array([], bool)),
            )
        if cell == "weak":
            r["index8_conditional"] = rate((designated & (data["later"] <= H))[screened])
    return r


def diagnostics(seed):
    result = {}
    for cell in CELLS:
        # Moments after common thinning and deterministic priority. Stream zero always leads.
        sums = np.zeros(5)
        for family in range(1000):
            _, profit, _ = panel(seed, cell, family, 20, H, rows=2, forward=True)
            x, y = (profit - OVERHEAD).T
            sums += [
                x.mean(),
                (x * x).mean(),
                (x.reshape(-1, 5)[:, :-1] * x.reshape(-1, 5)[:, 1:]).mean(),
                y.mean(),
                (x * y).mean(),
            ]
        m, ms, xy, my, cross = sums / 1000
        result[cell] = dict(
            n_families=1000,
            sessions=1000000,
            mean=m,
            sd=np.sqrt(ms - m * m),
            within_block_lag1_cov=xy - m * m,
            between_member_cov=cross - m * my,
        )
    placebo = []
    for bias in (0, 10):
        tests = [screen(seed, "ordinary", i, 21, bias=bias) for i in range(1000)]
        placebo.append(
            dict(
                bias=bias,
                paired=rate(np.array([r[3][0] for r in tests])),
                full_screen=rate(np.array([r[0][0] for r in tests])),
            )
        )
    return {"allocated_moments": result, "placebo": placebo}


def cusum(seed):
    def maxima(cell, partition):
        # Each 250-day continuation is a separate family; independent whole sessions.
        vals = []
        for i in range(10000):
            _, profit, _ = panel(seed, cell, i, partition, 250, rows=1, forward=True)
            walk = np.r_[0, np.cumsum(4 - (profit[:, 0] - OVERHEAD))]
            statistic = walk - np.minimum.accumulate(walk)
            vals.append([statistic[:126].max(), statistic[126:].max()])
        return np.array(vals)

    train = maxima("weak", 40).max(axis=1)
    threshold = float(np.quantile(train, 0.96, method="higher"))
    validation = maxima("weak", 41).max(axis=1)
    decay = maxima("decay", 41)
    return dict(
        threshold=threshold,
        trained=len(train),
        false_250=rate(validation > threshold),
        first_after_decay=rate((decay[:, 0] <= threshold) & (decay[:, 1] > threshold)),
    )


def removal_sensitivity(data, cell, seed, threshold):
    """Replay the same admitted pilots through a prospective removal at quiescence."""
    pilot = data["pilot"]
    leaders = data["leader"]
    size = data["survivors"]
    stop = np.minimum(data["halt"], data["lockout"])
    scale, dollars = data["scale"].copy(), data["dollars"].copy()
    cusum_count = futility_count = 0
    for i in np.flatnonzero(pilot <= H):
        fills, profit, dip = panel(seed, cell, int(i), 2, H, forward=True)
        start = pilot[i] - 1
        pnl = profit[:, leaders[i]]
        net = pnl[start:] - OVERHEAD
        walk = np.r_[0, np.cumsum(4 - net)]
        alarm = (walk - np.minimum.accumulate(walk))[1:] > threshold
        futile = np.zeros(len(net), bool)
        if cell != "rare_loss":
            futile = np.cumsum(-0.003 * net - 0.003**2 * 2600 / 2) >= np.log(20)
        crossing = np.flatnonzero(alarm | futile)
        if not len(crossing):
            continue
        look = crossing[0]
        close = pilot[i] + look
        if close >= min(stop[i], H):
            continue
        cusum_count += int(alarm[look])
        futility_count += int(futile[look])
        if scale[i] > close:
            scale[i] = NEVER
        days = np.flatnonzero(fills[start:close]) + start
        equity = replay_active(days, pnl, dip, np.full(H, int(size[i]).bit_count() - 1))[0]
        dollars[i] = equity - H * OVERHEAD
    true = (cell == "weak") & (leaders == 0) & (scale <= H)
    return dict(
        cusum_removals=cusum_count,
        futility_removals=futility_count,
        false_scale=rate((scale <= H) & ~true),
        true_scale=rate(true),
        dollars_mean_boot95=mean_ci(dollars, seed),
    )


def bootstrap_sensitivity(data, cell, seed, forecast_ok):
    scale, dollars, leader = (data[k].copy() for k in ("scale", "dollars", "leader"))
    original = data["screen_mask"]
    screened = data["screen"].copy().astype(bool)
    changed = 0
    for family in range(len(scale)):
        result = screen(seed, cell, family, bootstrap=True)
        mask = int(np.dot(result[0], 1 << np.arange(8)))
        if mask != original[family]:
            changed += 1
            row = trial(seed, cell, family, forecast_ok, result)
            scale[family], dollars[family], leader[family] = (
                row["scale"],
                row["dollars"],
                row["leader"],
            )
            screened[family] = row["screen"]
    hit = (scale <= H) & (cell == "weak") & (leader == 0)
    return dict(
        families_with_changed_passers=changed,
        true_scale=rate(hit),
        true_screen_conditional=rate(hit[screened]) if cell in ALTERNATIVES else None,
        false_scale=rate((scale <= H) & ~hit),
        mean_dollar_difference_boot95=mean_ci(dollars - data["dollars"], seed),
    )


def build(directory):
    output = {}
    for seed in (261127, 261128):
        risk = json.loads((directory / f"{seed}-risk.json").read_text())
        forecast_ok = all(risk[f"{c}/dd0/all"][0]["upper_one_sided95"] <= 0.05 for c in STRESSES)
        detector = cusum(seed)
        summaries = {}
        paired = {}
        for cell in CELLS:
            with np.load(directory / f"{seed}-{cell}.npz") as data:
                summaries[cell] = summary(data, cell, seed)
                if cell in ("ordinary", "weak", "decay", "rare_loss"):
                    summaries[cell]["bootstrap_screen"] = bootstrap_sensitivity(
                        data, cell, seed, forecast_ok
                    )
                    summaries[cell]["removal_sensitivity"] = removal_sensitivity(
                        data, cell, seed, detector["threshold"]
                    )
                if cell == "forced":
                    # Eligible count = one fill plus one conflict for each losing member.
                    extra = data["fills"] + data["conflicts"]
                    summaries[cell]["higher_contention"] = {
                        "families": len(extra),
                        "extra_conflicts": int(extra.sum()),
                        "paired_extra_per_family_boot95": mean_ci(extra, seed),
                        "total_conflicts": int((extra + data["conflicts"]).sum()),
                        "false_scale": rate(data["scale"] <= H),
                        "dollar_difference": 0.0,
                    }
                if cell in PAIRED:
                    paired[cell] = np.array([data["scale"] <= H, data["dollars"]])
        contrasts = {}
        for other in PAIRED[1:]:
            false, dollars = paired[other] - paired["forced"]
            contrasts[other] = dict(
                false_scale_rate_diff=mean_ci(false, seed),
                executed_dollar_diff=mean_ci(dollars, seed),
            )
        output[seed] = dict(
            cells=summaries,
            paired_differences_from_forced=contrasts,
            forecasts=risk,
            diagnostics=diagnostics(seed),
            synthetic_decay_detector=detector,
        )
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    payload = json.dumps(build(args.directory), sort_keys=True, allow_nan=False).encode()
    args.output.write_bytes(gzip.compress(payload, mtime=0))
