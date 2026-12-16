# The funnel's engine gives the old engine's results

Date: 2026-12-16. Train and validation years only (2010-06-07 to 2024-11-25). No sealed session was
read. This is a check of code, not a test of an idea: it adds no trial.

## Question

The [one funnel](../superpowers/specs/2026-12-15-one-funnel-design.md) trades eight markets from 17:00
to 15:00 Chicago time on a new engine (`algua/funnel`). Does it play trades exactly as the engine
behind every stored idea score did?

## Method

`scripts/funnel_engine_parity.py` runs each idea file at its base setting on the old S&P cash sessions, with
the old sizing. Both engines then play the resulting entries: the old one on the MES store, the new one
on its own panel, built separately from the raw price files. Compared per trade: admitted or not,
outcome, the minute it ended, and net R with restated costs.

The idea files are the 1,080 on the research server (commit `7446d845`): the 944 scored ideas, the
idle ones and those that failed. Panel sources are the files fingerprinted in its `panel.json`.

## Result

| | |
|---|---|
| Ideas compared | 1,077 of 1,080 |
| of them with at least one trade | 1,061 |
| Sessions | 3,521 |
| Trades | 495,045 |
| Trades that differ | 0 |
| Largest gap in net R on one trade | 4e-15 (rounding) |

The three ideas not compared cannot run in the old engine at this setting:
`five_minute_or_high_break_close` and `five_minute_or_low_break_buy` ask for a bracket it refuses,
and `overnight_skew_regime_switch` raises an error of its own.

A seeded unit test (`tests/test_funnel_engine.py`) adds 3,000 random trades with trailing stops,
break-even stops, time exits and minutes without trades. They match too.

## The panel

3,609 sessions. 116 weekdays were dropped because the S&P did not trade into the last 15 minutes
(holidays and early closes). Each market is present on at least 3,582 sessions.

| Market | Minutes traded at night | in the day session | Cost level |
|---|---|---|---|
| S&P | 99% | 100% | 5,900 |
| 10-year notes | 87% | 99% | 110 |
| Crude oil | 97% | 100% | 70 |
| Natural gas | 72% | 99% | 2.9 |
| Gold | 97% | 99% | 2,700 |
| Copper | 91% | 95% | 4.2 |
| Euro | 96% | 100% | 1.1 |
| Yen | 96% | 99% | 0.0065 |

## Limits

- The old engine covers only the S&P from 08:30 to 15:00. Night trading, the other seven markets and
  their costs have unit tests but no older result to compare with.
- Slippage at night is assumed (two ticks), not measured.
- One fill rule is new: if nothing trades from 14:55 to 15:00, the position leaves at the last price
  with two ticks of slippage. The old engine stopped with an error there.
