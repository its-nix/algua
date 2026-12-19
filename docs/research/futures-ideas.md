# Intraday futures ideas: one file each

This is how research agents feed the futures desk funnel. An idea is one file. `vol_search` scores it
with the minute simulator on real MES cash sessions, train and validation only. Every trade risks the
same amount, **R**: the dollars lost at its own planned stop.

Train runs from June 2010 to November 2023 (`LONG_SPLIT`). Before MES first traded on 2019-05-06,
the full-size ES contract stands in for it: same index, prices and tick, imported with
`algua data import-es-proxy` as research-only snapshots per quarterly contract. Validation and
sealed years are unchanged.

## Write an idea

Create `algua/futures/ideas/<id>.py`:

```python
from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "<id, same as the file name>",
    "family": "breakout | reversion | momentum | seasonality | event | volatility | flow | other",
    "mechanism": "Who is forced to trade, and why that pays the desk (one or two sentences).",
    "source": "Paper, practitioner source or 'original'",
    # Integers only, fixed before any result. Put the four that matter most first: they are tuned.
    "params": {"stop_pct": 25, "target_pct": 50},
    # Optional "regime": "calm" or "volatile", only if the mechanism needs it.
}


def rule(bars, ctx, p):
    """Return Candidate(index, side, stop, target[, exit_index=, trail=, breakeven=]) entries."""
    if ctx.adr is None:
        return []
    stop = max(round(p["stop_pct"] * ctx.adr / 100), 8)
    ...
```

**Size distances as a share of `ctx.adr`,** the mean range of the prior 20 sessions in ticks. The
index was six times lower in 2010 than now, so a fixed number of ticks is a different trade each year.
`idea-check` rejects a stop that is always the same number of ticks. Scale entry thresholds (a gap, a
breakout distance) the same way. A stop under 8 ticks is mostly costs.

**What the rule sees**
- `bars` is one complete 08:30–15:00 CT cash session of the front MES contract: 390 `MinuteBar`s
  with Decimal open, high, low and close, plus volume. `_t(price)` converts a price to ticks
  (0.25).
- `ctx.prior_close` is the prior cash close in ticks on the same contract, or `None`.
- `ctx.adr` is the mean range of the prior 20 sessions in ticks, or `None` without that much history.
- `ctx.history` holds up to 200 prior sessions' `Summary` (range in ticks, and |close − open| per
  minute).
- `ctx.overnight` is the same contract's Globex trading since the prior cash close
  (`algua/futures/overnight_context.py`): half-hour `bars` (Chicago `start`, open, high, low,
  close in ticks, volume), oldest first, plus `open`, `high`, `low`, `close` and `volume`. The
  window starts at 15:00 CT on the contract's previous cash date (Monday's includes the Sunday
  reopen) and ends before 08:30 CT, so it is known before the first cash bar closes. It is `None`
  when nothing traded; a rule must handle that.
- `ctx.markets` maps `ZN`, `CL`, `6E`, `6J`, `GC`, `HG` and `NG` to the same day's
  `MarketPath` (`algua/futures/cross_market.py`): `closes[i]` is that market's last price in the
  minute of MES `bars[i]` (390 floats, carried forward through quiet minutes), plus
  `prior_close` (its last trade before 08:30 CT) and `prev_cash_close` (its previous cash-window
  close). Prices are in each market's own units, so compare changes or returns, not levels. A
  market that did not trade is absent, and any value can be `None` or NaN; a rule must handle that.
  Read `closes` only up to the decision index, as with `bars`.
- `ctx.sessions` holds up to 60 earlier loaded cash sessions' full minute bars, oldest first
  (the same `MinuteBar`s as `bars`; a skipped day is absent). Use it for things a `Summary`
  cannot give, such as the minute of the prior session's high or low, its VWAP or close-auction
  path, or analogue paths. Check `s[0].contract` when a level must be on the current contract,
  because a roll changes prices. Compute what you need once per session: scanning all 60 at every
  minute is slow.
- The rule may use bars up to and including `bars[index]` only: the entry is a limit at that bar's
  close, filled through the H3 simulator from the next minute.

**What the desk enforces for you**
- One contract, one position at a time: a candidate is skipped while an episode is open.
- A fixed bracket per candidate: `stop` and `target` in ticks.
- An optional time exit per candidate: `exit_index` is the bar whose open closes the position
  (with the 1-tick timed-exit slippage) or cancels an entry that has not filled. Use it for a
  clock exit (`exit_index=180` is 11:30 CT) or a hold (`index + 30`). It must be at least
  `index + 2` and below 390, or the candidate is skipped. Without it the bracket runs to the
  14:55 CT exit. Episodes with a time exit carry the simulator version `mes-minute-time-exit-v1`.
- An optional managed stop per candidate, in ticks: `trail=N` keeps the stop N ticks behind the
  best price since the fill, and `breakeven=N` moves it to the entry once the trade is N ticks in
  profit. Use either or both, with or without `exit_index`. The stop only tightens, a moved stop
  applies from the next minute, and the fill minute counts only its close. Both must be positive
  integers, or the candidate is skipped. Episodes with a managed stop carry the simulator version
  `mes-minute-managed-stop-v1`.
- A timed exit at 14:55 CT; flat by 15:00 CT.
- Costs: $0.60 per side, 1-tick stop and timed-exit slippage. Research restates them at one index
  level (5,900 points), because the same cost took a far larger share of each trade in early years.
  Research R is therefore not the money an account would have made then.
- A limit fills only when price trades through it.

**Rules**
- Pure function: no files, network or randomness.
- Integer parameters only.
- Never edit a file after it has been scored: a change is a new, counted variant.
- Check it on invented data with `algua futures idea-check <id>`.

## How an idea is judged

`algua futures idea-run` scores new or changed files. `algua futures idea-report` screens them.
First, an **activity gate**: a rule must propose at least 40 entries on train sessions. That
count uses no P&L, so it adds no selection bias. An idle rule is logged with its count, is not
scored and does not count as a trial.

**Settings.** An idea runs at its base parameters and at 2/3 and 3/2 of each of its first four, one at a
time: at most nine settings. The one with the highest train t is kept, if it has at least 40 train
trades. A setting that raises an error counts as one that lost.

A **candidate** passes every check of **screen v3** (`algua/futures/screen_v3.py`) on train:

1. The kept setting's train t, over daily R with zero days included, is at least T\*. T\* is calibrated
   on fake ideas that go through this same procedure, so at most 2% of worthless ideas pass.
2. At least two-thirds of the other settings make money.
3. It beats the matched random-entry control.
4. No single quarter carries the profit, and at least 3 of 4 chronological blocks make money.
5. It makes money in both the calmer and the more volatile half of sessions, unless the file declared
   its `regime`.

Validation and the result without the best 5% of days are reported, never required. The screen
changes only by a new preregistered calibration, never from which real ideas would pass:
[protocol and result](2026-12-10-screen-v3-preregistration.md).

**Trade often enough to be seen.** In the calibration, a real edge of +0.10 R per trade passed the
screen 28% of the time when it traded on 8% of days, and 81% at 30% of days.

Ideas written in fixed ticks before 2026-12-11 were converted once by a committed formula
([design](../superpowers/specs/2026-12-10-volatility-sized-measurement.md), section 5).

The report also shows each idea's largest daily P&L correlation with the other ideas that made
money in train. The desk wants members that do not move together.

A candidate is not an edge. It goes to independent review, then to the blind holdout judge
(`algua/funnel/exam.py`, PRD §9.2). The judge replays the kept setting once on the sealed years at
actual costs. A pass needs a positive sealed result and t ≥ 3 over all years together. Research never sees holdout numbers, and the sealed years
are never loaded by research.

## Continuous loop (VPS)

**Units and locations**
- Units: `algua-futures-ideas.timer` and `algua-futures-ideas.service`, user `algua`.
- Checkout: `/home/algua/Projects/algua-futures`, local branch `futures/vps`.
- Private MES store: `/home/algua/algua-data/mes-store`.
- Ledger and loop state: `/home/algua/algua-data/futures-ideas`.
- The next cycle starts 5 minutes after the previous one ends. A provider quota error pauses the
  loop for 60 minutes.

**One cycle** (`.opencode/scripts/futures-idea-cycle.sh`):
1. Merge harness updates from the deployed `main` checkout, which `algua-deploy` keeps on CI-green `main`.
2. The futures agent (OpenCode via `run_agent.sh --mode futures`) writes about five new idea files.
   It runs in a throwaway worktree with the store and ledger hidden. A rotating focus over 10
   mechanism areas and the ledger summary steer it.
3. The driver imports only new files that pass lint and `idea-check`.
4. It runs `idea-run` in a no-network, read-only jail.
5. It writes `docs/research/futures-idea-cycles/<stamp>.md` and `loop/candidates.json`, then
   commits locally.

The VPS cannot push. The operator fetches the branch with `git fetch vps-futures futures/vps`.


**Model fallback.** `ALGUA_FUTURES_MODELS` in `/home/algua/.config/algua/futures-models.env` lists
provider/model ids in order. When a model's provider fails terminally (usage limit, bad auth), the
cycle skips it for `ALGUA_FUTURES_BACKOFF_MIN` minutes and runs the next one; each cycle records
the model it used in `cycles.jsonl`. Prefer strong models only: every worthless idea has a small
chance of passing by luck.

**Outside sources (PRD §13).** The owner steers the loop's reading through
`deploy/futures/sources.yaml`, which lists YouTube channels and arXiv searches. No model runs while
sources are fetched:

- **Papers** are fetched on the VPS by `algua futures sources-fetch`, at most once a day, inside the
  cycle.
- **Video transcripts** are made on the operator Mac by `scripts/fetch_video_sources.sh` with the Nix
  `watch` skill. Both Mac steps run every 4 days from one T3 scheduled task
  (`scripts/fetch_mac_sources.sh`, `docs/agent/survey-run.md`), which also writes the survey note
  in `algua-kb/sources/`. YouTube refuses the VPS's datacenter address. Both steps queue into the
  funnel's reading folder, which the `reading` theme reads.

- **X posts** are found on the operator Mac by `scripts/fetch_x_sources.sh`. It runs the official
  `grok` CLI headless and read-only, with X post search under the owner's SuperGrok sign-in. It
  keeps only systematic rules, never one-day plans built on price levels. Grok's summary is weaker
  provenance than a paper, so every idea keeps the post URL.

Each item is queued once in `$ALGUA_FUTURES_IDEA_DIR/sources/`. Each cycle takes one item, rotating
source kinds equally, and the agent reads it as data. The agent turns every claim it can honestly
test as an MES intraday rule into a file whose `META["source"]` starts with `source:<id>`. It says
in its note why it skipped any claim.

`cycles.jsonl` records each cycle's source and the ideas written from it, so the ledger can show
which sources yield anything. An empty queue falls back to the focus lens. To widen the funnel, add
a channel or query; delete one that keeps yielding nothing.

## Supervision

The loop is watched by a 10-minute watchdog and an hourly supervisor. Their jobs, the screen
calibration rule and the ordered backlog are in the
[self-improving funnel spec](../superpowers/specs/2026-12-08-self-improving-futures-funnel.md).
For each candidate, a model provider different from the author reviews the code for look-ahead and
independently reproduces the train result before it goes to the blind holdout screen. Nothing in
this loop reads sealed years or trades.
