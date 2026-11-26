---
name: author-a-strategy
description: How to author a new algua strategy module — the CONFIG + signal + construction contract (signal scores, named construction policy), the bar schema the function receives, available features, where the file goes, and the GENERATED_BY/additions-only discipline. Use when writing a strategy.
---

# Authoring an algua strategy

This playbook belongs to the frozen stock lane. For futures research inputs and the one-way
mailbox, use PRD §§6 and 13. Stock outcomes stay outside futures research (§20).

A strategy is a **single Python module** at `algua/strategies/<family>/<name>.py` (created via
`uv run algua strategy new <name> --family <slug>`) that exposes two names: `CONFIG` and
`signal`. The loader imports it by bare name (`load_strategy("<name>")`), so the filename
stem **is** the strategy name and must match `CONFIG.name`. The implemented `context_v1`
alternative is described below. Family slugs may contain hyphens
(`mean-reversion`), which map to underscores on disk (`mean_reversion/`). Each family directory
must keep an **empty, side-effect-free `__init__.py`** — a family `__init__` must never import its
member strategies, because the loader relies on that for the single-import contract.

## signal → construction: the two halves

A strategy is split into two layers (issue #141):

1. **`signal(view, params)`** — the **authored** half. It returns a `pd.Series` of cross-sectional
   **scores** (higher = more attractive), NOT weights. This is your alpha.
2. **construction** — a **named, library-provided policy** (declared in `CONFIG.construction`) that
   maps scores → target weights under a risk convention. You pick a policy; you don't write
   weight math in the strategy.

The loader wraps both into a `LoadedStrategy` adapter that composes `construct(signal(view), view)`
and exposes the protocol-level `Strategy.target_weights(features)` — so authored modules never
define `target_weights` (or any weight logic) themselves. After construction, the **#135 hard risk
walls** (gross-exposure, concentration, short bounds — `algua/risk/limits.py::validate_decision_weights`)
run **centrally**; you neither re-implement nor weaken them.

## The contract

```python
"""<one-line description of the strategy>."""
from __future__ import annotations  # MUST be the first statement (after the docstring)

from typing import Any

import pandas as pd

from algua.contracts.types import ExecutionContract
from algua.strategies.base import StrategyConfig

GENERATED_BY = "agent"  # module-level marker; place it after the imports (not before __future__)

CONFIG = StrategyConfig(
    name="momentum_lb40",                                   # MUST equal the filename stem
    universe=["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL"],
    execution=ExecutionContract(rebalance_frequency="1d", decision_lag_bars=1),
    params={"lookback": 40},                                # signal params
    construction="top_k_equal_weight",                      # a policy id (see list below)
    construction_params={"top_k": 3},                       # validated per-policy at load
)


def signal(view: pd.DataFrame, params: dict[str, Any]) -> pd.Series:
    """Pure, cross-sectional, per-bar. Given the point-in-time view of bars UP TO the
    current bar, return a SCORE per symbol (higher = more attractive — NOT a weight). The
    construction policy named in CONFIG turns these scores into target weights, and the engine
    applies the t→t+1 decision lag centrally — do NOT shift or peek ahead yourself."""
    lookback = int(params["lookback"])
    wide = view.reset_index().pivot(index="timestamp", columns="symbol", values="adj_close")
    wide = wide.sort_index()
    if len(wide) <= lookback:
        return pd.Series(dtype="float64")
    return (wide.iloc[-1] / wide.iloc[-1 - lookback] - 1.0).dropna()
```

Rules that matter:
- `signal` is **pure** (no I/O, no network, no global state) and **cross-sectional**: it returns a
  `pd.Series` of **scores** indexed by symbol for the current bar. Return an empty
  `pd.Series(dtype="float64")` when you can't form a view (e.g. not enough history yet).
- **Scores are not weights.** Don't normalize, clip, or size — that's the construction policy's job.
  A missing or non-finite score means **"no opinion — not selectable"**: construction *drops* it
  (it is never coerced to `0.0`, so a real `0.0` score stays distinct from "no score").
- **Match the score to the policy.** `top_k_equal_weight` only *ranks* (the sign and scale of a
  score are irrelevant — only the order matters), whereas `equal_weight_positive` and
  `score_proportional_long` select on **sign** (only strictly-positive scores get weight) and the
  latter weights by **magnitude**. Produce scores whose sign/scale carry the meaning the policy reads.
- **Never look ahead.** The `view` contains bars only up to the current timestamp, and the engine
  enforces the `t→t+1` execution lag (`decision_lag_bars=1`). Do not re-implement or weaken this.
- `rebalance_frequency` is `"1d"` (daily) only. This retargets portfolio weights each day;
  it does not implement weekly/monthly fixed-share holding. Frozen scores or repeated target
  weights still rebalance daily. Do not change an admitted holding claim to fit the engine.
- **Preflight all mandatory controls before numerical work.** The traded strategy obeys the
  supplied top-20 construction. A broad diagnostic control may use equal_weight_positive with
  positive scores on its stated eligible universe; mark its CONFIG.params evaluation_role=benchmark
  and benchmark_for=<primary name>, matching its paired sweep task. Keep identical market data,
  execution, terminal handling and conservative feature_lookback/embargo. Its ordinary smoke,
  registration and promotion routes refuse the marker; the primary agent tests it in the paired
  sweep batch. Do not silently substitute top-20 for a broad control. If a required holding rule
  or control is genuinely unsupported,
  report the actual incompatibility rather than relabeling the experiment or inventing metrics.
  Record the existing non-refuting `run_error` outcome, with reason prefix `unsupported_cadence:`
  or `incompatible_control:`. This is an engineering failure, not evidence against the hypothesis.
  A legacy non-chooser caller may retry a structurally incompatible control up to the existing
  `MAX_IDEA_ATTEMPTS` cap; do not invent a new outcome or claim that this prompt removes that risk.
- **Prices: derive returns/momentum from `adj_close`, NEVER raw `close`.** Do **not** rationalize
  raw close/volume as "leak-safe" — raw is corporate-action **CONTAMINATED**: a split inside a
  lookback window fabricates fake momentum, and dividends distort returns. `close` is kept only for
  reference / notional sizing, not for return computation. The choice is a **three-way** trichotomy
  (raw contaminated / PIT-adjusted correct / future-restated leaky), not "raw safe vs adjusted
  leaky" — see `algua-kb/principles/research-methodology.md` and `docs/contracts/bar-schema.md` as the
  source of truth.
- **Volume: no adjusted-volume column exists** — raw `volume` carries split discontinuities (the
  share count jumps at a split). If a signal uses volume across a window that may span a split,
  normalize / handle it deliberately and understand the limitation — do **not** treat raw volume as
  clean flow.
- **Authoring hygiene (lessons from #521):**
  - **Sort before positional indexing.** Call `.sort_index()` on the pivoted frame **before** any
    positional `.iloc[-1]` / `.iloc[-1 - lookback]` — never assume the view/pivot is already sorted.
  - **Guard the window count.** When averaging a trailing window (`.mean()` over the last N bars),
    require the expected number of **non-NaN** observations first — pandas `.mean()` skips NaN and
    silently shrinks a sparse window, so a thin window produces a mean off fewer bars than intended.
  - **Guard the denominator.** Guard zero / non-finite denominators (e.g. a volume-ratio surge) so a
    divide-by-zero doesn't emit `inf`/`NaN` scores.
- **Read the methodology AND the risk conventions before authoring.**
  `algua-kb/principles/research-methodology.md` covers the leakage vectors no wall catches — full-sample
  fitting, target leakage inside a custom feature, the raw/PIT-adjusted/restated price-provenance
  trichotomy, and the `signal_panel` parity-vs-validity trap. `algua-kb/principles/risk-conventions.md`
  covers weight-space risk — inverse-vol sizing, drawdown-based weight decay, conviction sizing, and
  the "R:R is the wrong yardstick" point. Note **where** that risk now lives: judgment that shapes
  the *score* (e.g. conviction sizing, slow-moving signals) stays in `signal`; judgment that shapes
  *weights from scores* (selection, weighting scheme, gross normalization) belongs in the
  **construction policy**. The rules here are the floor, not the whole job.

## Construction policies

The policy id in `CONFIG.construction` is resolved at load against `algua/portfolio/construction.py`.
The starter library (`construction.py::CONSTRUCTION_POLICIES`):

| Policy id | `construction_params` | What it does |
|---|---|---|
| `top_k_equal_weight` | `{"top_k": <positive int>}` | Hold the top-`top_k` names by score, equal weight `1/k`. Pure ranking — score sign/scale ignored. |
| `equal_weight_positive` | *(none)* | Equal-weight every name with a strictly-positive score. |
| `score_proportional_long` | *(none)* | Clip negatives to zero, weight the positives proportionally, normalized to gross `1.0`. |

`construction_params` are validated per-policy at load time — an unknown policy id, an unknown
param key, a missing required param (`top_k`), or a non-finite value all fail closed.

**Research workers use existing named construction policies.** If no library policy fits the
assigned hypothesis, report that limitation for separately authorized engineering work. Do not
edit the CODEOWNERS-protected `algua/portfolio/construction.py` or substitute inline math.
An authorized extension would add a named `ConstructFn` and its registration in `_POLICIES`.
Keeping construction in the library is what lets the identity hash, per-policy validation and
the sweep `construction.<key>` namespace see it. A policy receives `(scores, view, params)`; `view`
is the same PIT bar-schema frame the signal saw (passed so a future vol-targeting policy can size
off prices with no contract change — the starter policies ignore it).

## Overlays (optional): regime gating and stops, after construction

`CONFIG.overlays` is an ordered list of `OverlaySpec(policy=<id>, params={...})` applied INSIDE the
loader's `construct()` — after the construction policy, before the capacity cap — in the backtest
loop, the fast path, and both lanes alike. Overlays are **stateless** functions of the PIT `view`
(no entry price, no position ledger) and **tighten-only**: they may zero, drop or scale down a
weight, never add a symbol, scale up, or flip a side. Freed weight is cash.

```python
from algua.portfolio.overlays import OverlaySpec

CONFIG = StrategyConfig(
    ...,
    overlays=[
        OverlaySpec(policy="regime_gate", params={...}),   # book-level exposure multiplier
        OverlaySpec(policy="trailing_stop", params={"lookback": 60, "stop_pct": 0.15, "cooldown_bars": 5}),
    ],
    feature_lookback=252,  # MUST cover the longest overlay window (the loader checks this)
)
```

| Policy id | params | What it does |
|---|---|---|
| `regime_gate` | `trend_window, dd_window, turb_window, z_window, shock_window, fast_lookback, persistence` (ints ≥1; `persistence <= dd_window`, and BOTH `persistence <= 63` and `fast_lookback <= 63`), `dd_threshold, shock_return` ∈ (0,1), `turb_z, fast_turb_z` > 0, `neutral_exposure, risk_off_exposure, fast_exposure` ∈ [0,1] (`risk_off <= neutral`) | Scales every weight by `min(slow, fast)`. Slow: counts trend / drawdown / turbulence stresses on the equal-weight index of YOUR universe (0 → 1.0, 1 → `neutral_exposure`, ≥2 → `risk_off_exposure`); the state IN EFFECT is the most recent `persistence`-bar same-state run found within the last 63 bars (`REGIME_SEARCH_BARS`) — none found → risk-on. Fast: a `shock_window`-bar index drop past `shock_return` or a turbulence spike within the last `fast_lookback` bars applies `fast_exposure`. Window = `max(trend, dd, turb+z, shock+fast_lookback) + 63` (the declared window covers the WHOLE 63-bar search horizon, so every leg is defined over every bar the search can select). **Precondition**: `turb_window` must exceed the number of distinct symbols in the view, or the trailing turbulence covariance cannot be full rank — `regime_gate` raises `OverlayError` rather than run degraded; size `turb_window` above your universe count. |
| `trailing_stop` | `lookback` ≥1, `stop_pct` ∈ (0,1), `cooldown_bars` ≥0 | Zeroes a name more than `stop_pct` below its `lookback`-bar rolling high, and keeps it at zero while that breach fired within the last `cooldown_bars`. Window = `lookback + cooldown_bars`. |

Rules: the regime reads only your universe (no SPY/VIX — see `algua/features/regime.py`); a
component without enough history is not stressed, and `turbulence` itself is NaN — read as "not
stressed" — whenever the trailing covariance is rank-deficient (perfectly correlated members, or
more qualifying symbols than the covariance window); a stop never zeroes a name for lack of data.
Do NOT smuggle regime or stop logic into `signal()` — it pollutes the alpha, escapes the sweep
namespace, and is invisible to identity. If the hypothesis needs an unavailable overlay, report
that limitation for separately authorized engineering work; research workers never edit protected
overlay files. An authorized extension would add the policy, validator and `lookback(params)` in
`algua/portfolio/overlay_policies.py` and register it in `_OVERLAYS` in
`algua/portfolio/overlays.py`, using the shared `OverlayError` and param helpers in
`algua/portfolio/overlay_validation.py`. All three files are CODEOWNERS-protected.

## The bars you receive

`view` is **long-format** (see `docs/contracts/bar-schema.md`): a tz-aware UTC `timestamp` index
(session date at midnight for daily) and columns `symbol, open, high, low, close, adj_close,
volume`. Pivot to wide when you need a matrix:

```python
wide = view.reset_index().pivot(index="timestamp", columns="symbol", values="adj_close")
wide = wide.sort_index()  # never assume the pivot is already sorted before positional .iloc
```

### Declare the whole state history, not just the indicator window

`source_recipe.assess_recipe` checks window capacity using the declared `feature_lookback`.
A `feasible` advisory does not inspect authored code or prove that persistent state fits.
Derive the history requirement before authoring, for the primary, every control and the largest
sweep parameters. Include return endpoints, nested rolling windows and the state search horizon.
For example, a 20-bar return evaluated at each of the last 5 decisions needs **25 closes**,
not 21. A conservative `feature_lookback=25` covers that entire dependency.

Keep `execution.warmup_bars` consistent with the first valid decision. Warmup only delays calls;
it does not make an under-declared lookback valid. An expanding backtest prefix is not permission
to depend on history outside the declaration. Recompute finite state from the declared trailing
bars on every call; never retain module globals or assume calls arrive in chronological order.
An unbounded "hold until the next opposite event" latch cannot be represented honestly by the
indicator's lookback. Report that incompatibility as `run_error`; do not silently impose a reset
or shorten the hypothesis to pass preflight.

This executable **synthetic example** applies only to an explicitly finite five-decision event
memory, with neutral state when no event occurs in that window. It is not a replacement for an
unbounded holding rule, a construction policy or an overlay:

```python
import pandas as pd

RETURN_BARS = 20
STATE_BARS = 5
REQUIRED_BARS = RETURN_BARS + STATE_BARS


def bounded_state_scores(view, params):
    prices = view.reset_index().pivot(
        index="timestamp", columns="symbol", values="adj_close"
    ).sort_index().tail(REQUIRED_BARS)
    if len(prices) < REQUIRED_BARS:
        return pd.Series(dtype="float64")
    # Missing observations are not neutral events or zero returns.
    prices = prices.loc[:, prices.notna().all() & (prices > 0).all()]
    returns = prices.pct_change(RETURN_BARS, fill_method=None).tail(STATE_BARS)
    events = pd.DataFrame(float("nan"), index=returns.index, columns=returns.columns)
    events = events.mask(returns > 0.02, 1.0).mask(returns < -0.02, -1.0)
    return events.ffill().iloc[-1].fillna(0.0)
```

For this example declare `feature_lookback=REQUIRED_BARS` and conservatively
`warmup_bars=REQUIRED_BARS`. Before numerical research, use synthetic fixtures to compare scores
on a long prefix and its declared suffix, at the first valid decision and later decisions.
Change discarded older bars and call decisions out of order: results must agree. Exercise short
and sparse inputs, not only a full-history smoke. See `tests/test_author_state_history.py`.
Re-run the existing source-recipe preflight with the **true common** lookback. If it no longer
fits the pinned windows, report the limitation; do not lower the declaration, change the profile,
rewrite an attempt or force a tried idea back into the campaign.

## Available features — reuse before you reinvent (the factor catalogue)

`algua/features/` holds pure, composable **factors** (momentum, z-score, …). Before writing a
`signal`, discover what already exists instead of re-deriving it — read `algua/features/indicators.py`
and `algua/features/alphas.py`, or grep the `@factor(...)` decorations for the catalogued specs
(name, summary, kind, tags, `data_needs`, `import_path`).

Prefer composing a catalogued factor over re-implementing it. Import it **at module top level via
its `import_path`** — e.g. `from algua.features.indicators import momentum`. Do **not** import a
factor lazily inside `signal` (a function-body or dynamic import escapes the live-gate `code_hash`
closure, so a later factor change would silently fail to invalidate your strategy's backtest/live
identity). A bespoke factor is fine when nothing fits — keep it pure (`features/` imports nothing
beyond `contracts`), and consider cataloguing it with `@factor(...)` from `algua.features.catalogue`
so the next strategy can reuse it.

## Reuse vs. new logic

- **Parameter variant** of an existing idea: import its `signal` and define a new `CONFIG` —
  `from algua.strategies.momentum.cross_sectional_momentum import signal`. Vary `params`,
  `construction`, or `construction_params`.
- **New signal**: write a new `signal`. Look at
  `algua/strategies/momentum/cross_sectional_momentum.py` as the reference implementation (it pairs
  a trailing-return `signal` with `top_k_equal_weight`).

## Tuning construction in a sweep

`backtest sweep` tunes signal `params` and construction params through one grid. A grid key prefixed
**`construction.`** tunes `construction_params` (re-validated by the policy); any other key tunes a
signal `param` and **must already exist** in the base `params` (a typo'd key is rejected, never a
silent no-op). So `construction.top_k` sweeps the policy's `top_k`, while `lookback` sweeps the signal.
A key prefixed **`overlay.<i>.`** tunes `overlays[i].params` (re-validated by that policy, including
the `feature_lookback` cover check), e.g. `overlay.1.stop_pct=0.1,0.15,0.2`.

## Optional: `signal_panel` (advanced acceleration hook)

`signal` is the **canonical** definition — paper and live call it per bar, and every backtest path
must reproduce its per-bar output (a static-universe backtest may instead compute the whole scores
matrix via `signal_panel`, but only behind the parity guard below — never trusted blindly). For the
common "stateless" case (scores at `t` are a pure function of the trailing window ending at `t`), the
per-bar Python loop is slow. A module **MAY** additionally define a module-level:

```python
def signal_panel(bars: pd.DataFrame, params: dict[str, Any]) -> pd.DataFrame:
    """Decision-time (PRE-lag) SCORES for the WHOLE period at once, indexed timestamp × symbol."""
```

The loader detects it and binds it as `LoadedStrategy.signal_panel_fn`; the backtest engine then
computes the whole **scores** matrix in one vectorized shot, then applies the construction policy
per bar. Rules:

- It is **NOT a second signal.** It MUST produce scores that, once constructed, yield weights
  **identical** to running per-bar `construct(signal(view), view)` on the expanding view at each bar.
  The engine enforces this with a **fail-closed WEIGHT-level parity guard**: on every run it
  re-checks the panel path against the per-bar path on a bounded deterministic sample of bars, and
  **raises** on any disagreement (it never silently falls back).
- Same purity rules as `signal`: pure, pandas-only, no I/O, no look-ahead. Return PRE-lag decision
  scores (the engine applies the `t→t+1` shift centrally — do not shift yourself).
- Rows without enough history must be all-NaN, exactly as the per-bar `signal` returns empty there —
  construction drops NaN scores, so those bars are flat.
- It is **optional and advanced** — only add it when the per-bar loop is a measured bottleneck. Most
  strategies should ship `signal` alone. If you add a panel fn, you **must** add a parity test
  (`pd.testing.assert_frame_equal(..., check_exact=False, atol=WEIGHT_TOL, rtol=0)`) proving the two
  paths agree, mirroring `tests/test_fast_path.py`.
- **PIT (point-in-time universe) runs always use the per-bar loop**, even when a panel fn exists —
  the as-of masking can't be reproduced by a whole-period panel fn. The fast path is static-universe
  only. See `algua/strategies/momentum/cross_sectional_momentum.py` for a worked example.

## Fundamentals and news inputs

Fundamentals and news ingestion has been removed pending a redesign, so no new fundamentals or
news snapshot can be produced and the former bundled fundamentals/news strategies are gone. Do not
author a strategy with `needs_fundamentals=True` or `needs_news=True`; author from bars only. If an
idea needs those inputs, report that the data is unavailable instead of substituting an OHLCV proxy.

## Multimodal research: `context_v1`

For an idea requiring the implemented shared bars/model context, scaffold once with the same
`strategy new` command, then replace its legacy callback with `STRATEGY_INTERFACE = "context_v1"`
and exactly one pure `score(context)` callback. Remove the scaffold's `signal`; do not add
`signal_panel` or `target_weights`. The callback returns scores, and existing construction/risk
policies still own weights. Declare required inputs in `CONFIG`; missing inputs must refuse.
Read `docs/acceptance/task2-score-backtest.md` for the supported canonical research path and its
limits. Context strategies are not supported by paper/live/frozen execution; model-backed
walk-forward and sweep remain refused. Report those limitations rather than changing interfaces
or dropping the model to obtain a passing result.

Use an exact existing `ModelRef` supplied for the experiment. For the offline linear producer,
`docs/agent/model-training.md` documents the frozen profile and pure scorer; inference must not
train, fetch data or resolve mutable registry state. Keep model warmup, training cutoff and actual
snapshot limitations. If the caller has not supplied an available pinned model or required
sidecar, report the missing input instead of inventing it.

## Discipline

- **Additions only.** Create a NEW file under `algua/strategies/<family>/` via
  `uv run algua strategy new <name> --family <slug>`. Do **not** edit or overwrite an existing
  strategy (especially the curated `cross_sectional_momentum.py`). Missing construction or overlay
  policies are limitations to report; extending their protected libraries requires separately
  authorized engineering work outside the research worker's role.
- Include a module-level `GENERATED_BY = "agent"` (after the imports) so machine-authored
  strategies are identifiable. Do not place it before `from __future__ import annotations`.
- After authoring, verify it loads and runs with the caller's exact bars snapshot, interval and
  required sidecars. Use `--demo` only when the experiment is explicitly synthetic. A missing
  required input is a reported limitation, never permission to switch datasets.
