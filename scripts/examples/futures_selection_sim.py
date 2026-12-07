"""Offline selection experiment. Synthetic one-slot policies, no broker or registry access."""

import argparse
import json

import numpy as np


def simulate(scenario: str, trials: int, seed: int) -> dict[str, object]:
    rng = np.random.default_rng(seed)
    rows = 8
    sessions = 500
    monthly_overhead = 150.0
    session_sd = 50.0
    scales = []
    null_scales = []
    delays = []
    draws = []
    dollars: list[float] = []
    for start in range(0, trials, 64):
        count = min(64, trials - start)
        # Null is gross edge exactly covering overhead, the hardest point null.
        edge = np.zeros((1, rows, sessions))
        if scenario in ("weak", "decay"):
            edge[:, 0, : sessions if scenario == "weak" else 125] = 8.0
        common = rng.normal(size=(count, 1, sessions))
        noise = (common + rng.normal(size=(count, rows, sessions))) / np.sqrt(2)
        pnl = session_sd * noise + edge + monthly_overhead / 20
        if scenario == "concentrated":
            pnl[:, 0, ::100] += 800.0
        if scenario == "model_error":
            pnl += 0.75 * session_sd * np.repeat(common[:, :, ::5], 5, axis=2)
        pnl -= monthly_overhead / 20
        equity = pnl.cumsum(axis=2)
        times = np.arange(1, sessions + 1)
        # Known Gaussian daily variance, fixed alternative, fresh confirmation stream.
        log_e = (8.0 * equity - times * 8.0**2 / 2) / session_sd**2
        indices = np.arange(1, rows + 1)
        threshold = -np.log(0.05 / (indices * (indices + 1)))
        # Synthetic blind screen, independently drawn; consumes no confirmation data.
        screen = rng.random((count, rows, 1)) < 0.05
        if scenario in ("weak", "decay", "concentrated"):
            screen[:, 0] = rng.random((count, 1)) < 0.6
        passed = (log_e >= threshold[None, :, None]) & screen & (times >= 100)
        hit = passed.any(axis=2)
        scales.extend(hit.any(axis=1))
        null_start = int(scenario in ("weak", "decay", "concentrated"))
        null_scales.extend(hit[:, null_start:].any(axis=1))
        delays.extend(times[passed.any(axis=1).argmax(axis=1)[hit.any(axis=1)]])
        # Report representative predesignated policy, including initial zero equity.
        curve = np.column_stack((np.zeros(count), equity[:, 0]))
        draws.extend((np.maximum.accumulate(curve, axis=1) - curve).max(axis=1))
        dollars.extend(curve[:, -1])
    return {
        "scenario": scenario,
        "trials": trials,
        "seed": seed,
        "probability_any_scale": float(np.mean(scales)),
        "probability_any_null_scale": float(np.mean(null_scales)),
        "median_first_scale_session_conditional": float(np.median(delays)) if delays else None,
        "median_policy_1_drawdown_dollars": float(np.median(draws)),
        "mean_policy_1_net_dollars": float(np.mean(dollars)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=261126)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    print(
        json.dumps(
            [
                simulate(name, args.trials, args.seed)
                for name in ("zero", "weak", "concentrated", "decay", "model_error")
            ],
            indent=2,
        )
    )
