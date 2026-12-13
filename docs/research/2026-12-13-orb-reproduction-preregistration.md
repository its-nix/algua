# Reproducing the 5-minute opening-range breakout on MES and NQ: preregistration (2026-12-13)

**Why:** the owner asked for a strategy that is known to work, as ground truth for the bench.
Algovibes (YouTube) rebuilt the Zarattini and Aziz (2023) 5-minute opening-range breakout on QQQ
and could not break it. His result matched the paper (win rate 24% vs 24%, Sharpe 1.17 vs 1.12),
it beat 199 of 200 coin-flip versions and it kept making money after the paper. No strategy in
the channel's saved transcripts survives on the S&P over the full history. The noise-band paper
and the viewer's trend strategy both lose on the S&P before 2020. This rule was never tested on
the S&P there.

Our earlier `opening_range_breakout` (`intraday_ideas.py`) is a different rule: a 30-minute range
and a fixed 24/48-tick bracket. So this one has never been run here.

**What had been seen before writing this:** the Algovibes transcript (`youtube-hrsyfccgooe`) and
no result of this rule on our data. Algovibes's QQQ results cover 2018-05 to 2026-10, so our NQ
years from 2018 are not blind. 2010–2017 on NQ, and the S&P in every year, are.

## Rule (from the paper, as the transcript states it)

- Look at the first 5-minute candle of the cash session (08:30–08:35 CT, 09:30–09:35 ET).
- Green (close above open): buy at the open of 08:35. Red: sell short. Flat: no trade.
- Stop at the low of that candle for a long, the high for a short. Target 10 times the risk.
- If neither is hit, exit at the 14:59 CT minute close. One trade a day.
- If the entry opens beyond the stop (zero or negative risk), no trade.
- A minute that touches both the stop and the target counts as the stop.

## Data, costs and measurement

- **MES:** the bench's complete cash sessions (`load_sessions`, ES proxy before 2019-05-06).
- **NQ:** owned Databento `NQ.v.0` minutes (2010-06-07 to 2024-11-25). Each day uses the contract
  with the most cash-session volume. A day missing any of the first six minutes is skipped;
  later missing minutes carry the last close.
- **Costs (micro contracts):** $0.60 commission plus 1 tick per side; a stop exit pays one more
  tick. MES tick $1.25 ($5 a point), MNQ tick $0.50 ($2 a point).
- **Primary measure:** each day's net P&L divided by one contract's notional at entry, zero on
  days without a trade; t is over every session in the window. The paper's size was capped by 4×
  leverage on most trades, so fixed notional is closer to it than fixed risk.
- **Windows:** train 2010-06-06 to 2023-11-26, validation to 2024-11-26. The sealed years are not
  read (the NQ files end before them; MES is cut at 2024-11-26).
- **Reported, not decisive:** gross t; win rate; R per trade; trades; the 2010–2016 and 2017–2023
  halves; each year's return; Sharpe on 2018-05-01 to 2023-02-17 (to compare with Algovibes).
- **Coin-flip control:** 200 runs with the same days and the same first candle, where a seeded
  coin picks the side and the stop moves to the matching end of the candle. Reported: the share
  of runs whose train t reaches the real one.

## Decision rule (fixed now)

Per market:

- **Clears the screen:** train t ≥ 2.70, validation return > 0, and at most 5% of coin-flip runs
  reach the real train t.
- **Near miss:** 1.5 ≤ train t < 2.70 and validation return > 0.
- **Fail:** anything else.

**Reproduction check (NQ only):** our version reproduces Algovibes if, on 2018-05-01 to
2023-02-17, its win rate is within 6 points of 24% and its Sharpe is at least half of 1.17.

What each outcome means:

- **NQ reproduces and clears:** the bench can pass a known edge. NQ sealed years are not blind
  (Algovibes published them), so NQ goes to the owner, not to the exam.
- **NQ reproduces but fails the screen:** the bench rejects an edge that others reproduced. That
  is evidence about the bar, and goes to the owner.
- **NQ does not reproduce:** look for a difference in data or rules before reading anything else.
- **MES clears:** it gets the MES exam once, unchanged (the S&P sealed years are blind for it).

No rule is changed after its result is seen. A coding error found after a run is fixed, rerun once
and recorded here.

**Prediction (before running):** NQ near miss or clear; MES weaker, probably a fail.
