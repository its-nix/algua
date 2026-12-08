# Intraday futures ideas: one file each

This is how research agents feed the futures desk funnel. An idea is one file. The existing H4
harness scores it: `intraday_search.evaluate_search` and the unchanged H3 simulator, with real MES
cash sessions on train and validation only. Every variant is counted.

Train runs from June 2010 to November 2023 (`LONG_SPLIT`). Before MES first traded on 2019-05-06,
the full-size ES contract stands in for it: same index, prices and tick, imported with
`algua data import-es-proxy` as research-only snapshots per quarterly contract. Validation and
sealed years are unchanged. Scores from the earlier 2019-2023 train window stay in the ledger's
`trials` table; rescoring a variant on the longer history does not count as a new trial.

## Write an idea

Create `algua/futures/ideas/<id>.py`:

```python
from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "<id, same as the file name>",
    "family": "breakout | reversion | momentum | seasonality | event | volatility | flow | other",
    "mechanism": "Who is forced to trade, and why that pays the desk (one or two sentences).",
    "source": "Paper, practitioner source or 'original'",
    "params": {"stop": 24, "target": 48},   # integers only (ticks or minutes), preregistered
}


def rule(bars, ctx, p):
    """Return Candidate(index, side, stop, target) entries in time order for one cash session."""
```

**What the rule sees**
- `bars` is one complete 08:30–15:00 CT cash session of the front MES contract: 390 `MinuteBar`s
  with Decimal open, high, low and close, plus volume. `_t(price)` converts a price to ticks
  (0.25).
- `ctx.prior_close` is the prior cash close in ticks on the same contract, or `None`.
- `ctx.history` holds up to 200 prior sessions' `Summary` (range in ticks, and |close − open| per
  minute).
- `ctx.overnight` is the same contract's Globex trading since the prior cash close
  (`algua/futures/overnight_context.py`): half-hour `bars` (Chicago `start`, open, high, low,
  close in ticks, volume), oldest first, plus `open`, `high`, `low`, `close` and `volume`. The
  window starts at 15:00 CT on the contract's previous cash date (Monday's includes the Sunday
  reopen) and ends before 08:30 CT, so it is known before the first cash bar closes. It is `None`
  when nothing traded; a rule must handle that.
- The rule may use bars up to and including `bars[index]` only: the entry is a limit at that bar's
  close, filled through the H3 simulator from the next minute.

**What the desk enforces for you**
- One contract, one position at a time: a candidate is skipped while an episode is open.
- A fixed bracket per candidate: `stop` and `target` in ticks.
- A timed exit at 14:55 CT; flat by 15:00 CT.
- Costs: $0.60 per side, 1-tick stop and timed-exit slippage.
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

A **candidate** passes every check:

1. Train net dollars are positive.
2. The train daily t statistic reaches the one-sided Bonferroni bar at 5% across every futures
   variant ever scored. The count includes the 88 hand-scored variants (56 intraday MES, 23
   overnight MES, 9 gold).
3. It beats the matched random-time control.
4. Its ±20% neighbours form a plateau: at least 80% of them are positive, and their median is at
   least half the base result.
5. It passes deletion robustness: no top-5% day or single quarter carries the result, and at least
   three of four time blocks are positive.
6. Validation net dollars are positive.

The report also shows each idea's largest daily P&L correlation with the other ideas that made
money in train. The desk wants members that do not move together.

A candidate is not an edge. It goes to independent review, then to the sealed screen in the evidence
engine (roadmap E1). Sealed years are never loaded by research.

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
the model it used in `cycles.jsonl`. Prefer strong models only: every scored variant raises the
bar, so a weak model's ideas cost real trials.

**Outside sources (PRD §13).** The owner steers the loop's reading through
`deploy/futures/sources.yaml`, which lists YouTube channels and arXiv searches. No model runs while
sources are fetched:

- **Papers** are fetched on the VPS by `algua futures sources-fetch`, at most once a day, inside the
  cycle.
- **Video transcripts** are made on the operator Mac by `scripts/fetch_video_sources.sh` with the Nix
  `watch` skill. Both Mac steps run daily from one launchd job (`deploy/macos/`,
  `scripts/fetch_mac_sources.sh`). YouTube refuses the VPS's
  datacenter address.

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

## Daily review (orchestrator)

1. **Health.** Check that the timer is firing, look at `loop/cycles.jsonl`, and fix anything that
   is failing.
2. **Sync.** Merge `futures/vps` into the roadmap branch and push.
3. **Candidates.** For each candidate:
   - A different model provider than the author reviews the code for look-ahead, then
     independently reimplements the rule and reproduces the train result.
   - A verified candidate goes to the desk evidence path (E1 sealed screen, then paper desk
     observation). Nothing in this loop reads sealed years or trades.
4. **Steer.** Re-rank the focus list. Add harness inputs the cycle notes ask for, such as overnight
   bars, other contracts or event calendars, when they are the bottleneck.
