# One funnel, part 1: engine and judge — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Score one rule on eight futures markets over the 17:00-15:00 Chicago day, with today's fill and
cost rules, and let the blind judge examine it with the same code.

**Architecture:** A new package `algua/funnel`. `panel.py` turns the owned minute files into one integer-tick
array per market (sessions x 1,320 minutes), memory-mapped. `engine.py` replays trades on those arrays and
scores a rule. `exam.py` is the judge. The old MES engine stays until part 3 replaces the idea loop; it is
the reference the new simulator is checked against.

**Tech Stack:** Python 3.12, numpy, pandas (already installed). No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-15-one-funnel-design.md`. Parts 2 (refinement, fake ideas, screen)
and 3 (Drive sheet, steps 1 to 3, link search) get their own plans.

## Global Constraints

- Trades open from 17:00 Chicago the evening before and are flat by 15:00. Markets: S&P, ZN, CL, NG, GC, HG,
  6E, 6J. No Nasdaq.
- Research never reads a row on or after 2024-11-26. Only the OS user `algua-judge` may.
- Fill rules are today's: limit at the decision minute's close, filled from the next minute only when price
  trades through it; stop before target within a minute; last entry decision at 14:43, unfilled entries
  cancelled at 14:50, timed exit at 14:55.
- Costs: the micro contract where one exists (it is dearer per unit), else full size. One tick of slippage
  on stops and timed exits, two ticks outside the market's main hours. Research restates costs at one price
  level per market; the exam uses actual costs.
- The 30 exam trades must be on separate days. Exam: sealed R > 0 and t >= 3 over research plus sealed.
- No licensed prices in the repository.

## Review Focus

- A minute with no trade (common at night in HG and NG): nothing fills, stops or decides on it. Task 3.
- A roll evening, when the new contract has no trades before 18:00 or 19:00: no entry until it trades, and no
  price carried over from the old contract. Task 2.
- Early closes and holidays: the session is dropped for every market, never left open. Task 2.
- A rule that peeks at later minutes: the score is refused. Task 4.
- A market missing on a day (copper after 2026-01-01): the group goes on without it. Tasks 4 and 6.

---

### Task 1: The market table

**Files:** Modify `algua/markets/specs.py`. Test `tests/test_funnel_panel.py`.

**Produces:** `MICRO` specs added to `SPECS` (`MCL MNG MGC MHG M6E MJY`); `TRADED: dict[str, Traded]` keyed
`SP ZN CL NG GC HG 6E 6J`, where `Traded(data: tuple[str, ...], tick: float, costed: str, main: tuple[int, int])`;
`GROUPS: dict[str, tuple[str, ...]]`.

| Key | Data | Tick | Costed as | Main hours (Chicago) |
|---|---|---|---|---|
| SP | ES then MES | 0.25 | MES | 08:30-15:00 |
| ZN | ZN | 1/64 | ZN | 07:20-14:00 |
| CL, NG | same | 0.01, 0.001 | MCL, MNG | 08:00-13:30 |
| GC | GC | 0.10 | MGC | 07:20-12:30 |
| HG | HG | 0.0005 | MHG | 07:10-12:00 |
| 6E, 6J | same | 0.00005, 0.0000005 | M6E, MJY | 07:20-14:00 |

Micros (point USD, tick, fee 0.60): MCL 100, 0.01; MNG 1000, 0.001; MGC 10, 0.10; MHG 2500, 0.0005; M6E
12500, 0.0001; MJY 1250000, 0.000001. Groups: `metals` GC HG, `energy` CL NG, `currencies` 6E 6J, `all`.

- [ ] Test `test_every_market_is_costed_at_its_dearer_contract`: for each `TRADED` row with a micro,
  `SPECS[costed].side_cost(p) >= SPECS[full].side_cost(p)`; every group member is a `TRADED` key.
- [ ] See it fail, implement, see it pass, commit.

### Task 2: The panel

**Files:** Create `algua/funnel/__init__.py`, `algua/funnel/panel.py`. Modify `algua/markets/minutes.py`.
Test `tests/test_funnel_panel.py`.

**Produces:**
- `MINUTES = 1320`; `index(hour, minute) -> int` (17:00 is 0, 08:30 is 930).
- `build(raw: Path, out: Path, through: date = SEALED, first: date = TRAIN_START, judge: bool = False) -> dict`
  writes per market `<key>.bars.npy` (int32, sessions x 1320 x [open, high, low, close, volume]),
  `<key>.contract.npy`, plus `panel.json` (sessions, `through`, source fingerprints, dropped counts).
- `Panel.load(path, end: date) -> Panel` with `.days: tuple[date, ...]`, `.bars[key]`, `.contract[key]`
  (0 = market absent that day). `load` re-applies `end`.
- `minutes.read(..., judge: bool = False)`: `through > SEALED` is allowed only with `judge=True` and the OS
  user `algua-judge`.

Rules: a session is labelled by its end date. The contract is the one with the most traded minutes in the
session (`v.0` files fix it from the day before), except MES, which follows `rolls.front_expiry`. S&P is ES
for sessions before `MES_START`. A minute with no trade has volume 0 and carries the same contract's last price;
before that contract's first known price it is 0. A session is dropped for every market when the S&P has no trade from
14:45 to 15:00. A market is absent when it has no trade from 14:00 to 15:00. A price more than 0.001 ticks
off the tick grid is an error.

- [ ] Tests on invented CSVs: `test_panel_places_bars_on_the_chicago_grid` (17:00 bar at 0 under both
  daylight and standard time, 14:59 bar at 1319, 15:00 bar absent); `test_untraded_minutes_carry_price_with_zero_volume`;
  `test_roll_evening_never_carries_the_old_contract`; `test_early_close_drops_the_session_for_every_market`;
  `test_panel_never_holds_a_sealed_session` (rows after the cutoff in the file, none in the panel, and
  `Panel.load(end=...)` trims a longer one); `test_only_the_judge_user_reads_sealed_files`.
- [ ] See them fail, implement, see them pass, commit.

### Task 3: The simulator

**Files:** Create `algua/funnel/engine.py`. Test `tests/test_funnel_engine.py`.

**Produces:**
- `Trade(index, side, stop, target, market="SP", exit_index=None, trail=None, breakeven=None)`, distances in
  ticks, all positive.
- `Fill(entry_index, entry, exit_index, exit, outcome)`; `entry_index` is None when unfilled. Prices in ticks
  before costs of slippage; outcomes are today's names.
- `replay(bars: np.ndarray, trade: Trade) -> Fill` on one (1320, 5) array.
- `net_r(market, trade, fill, level: float | None) -> float`: `level` None means actual costs.

Port the order of events in `algua/futures/simulator.py::simulate` exactly. One difference: if nothing
trades from 14:55 to 15:00, the position leaves at the last price with two ticks of slippage.

- [ ] Test `test_replay_matches_the_old_simulator`: 3,000 random cash sessions and brackets (seeded, with
  trails, break-evens, time exits and zero-volume minutes) through both; same outcome, fill minutes and net R to 1e-9.
- [ ] Tests `test_no_fill_stop_or_decision_on_an_untraded_minute`, `test_night_exits_pay_two_ticks`,
  `test_position_is_closed_when_nothing_trades_at_the_end`, `test_costs_are_restated_only_downward`.
- [ ] See them fail, implement, see them pass, commit.

### Task 4: Scoring a rule

**Files:** Modify `algua/funnel/engine.py`. Test `tests/test_funnel_engine.py`.

**Produces:**
- A rule is `rule(day: Day, p: dict[str, int]) -> list[Trade]`. `Day` has `.date`, `.bars[key]` (read only),
  `.adr[key]` (mean full-session range of the prior 20 sessions of that market, ticks), `.prior(key, k)` (bars k sessions back, at most
  60) and `.history[key]` (up to 250 prior sessions' open, high, low, close, volume, contract).
- `score(panel, rule, params, markets, first, last, level=True) -> Score` with `.days`, `.daily` (markets x days, net R),
  `.gross` (same, before costs), `.control` (matched random entry), `.trades` (filled, markets x days).
- `Score.total() -> np.ndarray`, the sum over markets. One open position per market.
- `LookAhead(ValueError)`.

The look-ahead check runs on every 50th scored day and on every day with a trade among the first 20: everything after
the decision minute is overwritten in all markets, the rule runs again, and the same trade must come back.

- [ ] Tests: `test_a_rule_that_peeks_is_refused`; `test_group_goes_on_without_an_absent_market`;
  `test_one_position_per_market_at_a_time`; `test_adr_uses_only_earlier_sessions`;
  `test_control_takes_the_same_minute_and_side_on_another_day`.
- [ ] See them fail, implement, see them pass, commit.

### Task 5: The same answers on real data

**Files:** Create `scripts/funnel_engine_parity.py` (it imports the old engine, which `algua/studies` may
not, and is deleted with it in part 3); add `algua funnel build-panel` in `algua/cli/funnel_cmd.py`. Create
`docs/research/2026-12-16-funnel-engine-parity.md`.

For every idea file already scored (944, copied from the server's branch) at its base setting on train and validation:
take the old rule's candidates on the old sessions, replay them with both simulators, and compare outcome,
minutes and net R per trade, then each idea's daily total.

- [ ] Build the research panel from `~/algua-data`; set each market's cost level (mean close of its last 20
  research sessions, two significant figures) in `TRADED` and pin it.
- [ ] Run the parity study. Expected: 0 trades differ. Any difference is explained and fixed, not waived.
- [ ] Write the record, with counts only. Commit.

### Task 6: The judge

**Files:** Create `algua/funnel/exam.py`. Modify `algua/cli/futures_research_cmd.py` (`holdout-judge`, `holdout-submit`),
`deploy/systemd/algua-futures-judge.service`, `deploy/systemd/README.md`, `docs/architecture.md`,
`AGENTS.md`. Delete the judging half of `algua/futures/holdout.py` and its tests once nothing calls it.

**Produces:** `submit(inbox, source: str, exam: dict)`, where `exam` holds `params`, `markets` and `research` (sessions, sum,
sum of squares); `judge(panel_path, inbox, state)`; the same `verdicts.jsonl`, `owner.json` and
`summary.json`, so earlier verdicts stay and nothing is judged twice.

- [ ] Tests: `test_thirty_trades_must_be_on_separate_days` (eight markets on 29 days is inconclusive, 30 is not);
  `test_judge_scores_once_and_publishes_counts_only`; `test_judge_uses_actual_costs`;
  `test_copper_ending_early_leaves_the_group_running`.
- [ ] See them fail, implement, see them pass, commit.
- [ ] Full Linux suite, ruff, mypy, import contracts. Push through the gate, open the PR, merge when green.
- [ ] On the server: copy the owned raw files to the judge's private folder, build its panel as
  `algua-judge`, and run the judge once on an empty inbox. No sealed value is printed.
