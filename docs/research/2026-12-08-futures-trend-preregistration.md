# Preregistration: multi-market futures trend (lab, research only)

Registered 2026-12-08, before the `futures_1d` panel was built or any trend result was seen. The owner
approved it as research only. It changes nothing the desk may trade: the PRD keeps the desk intraday,
and every bot-friendly prop firm on file requires positions to be flat by the end of the day
(`2026-11-26-funded-futures-routes.md`). A multi-day trend result could therefore only run on the
owner's own IBKR account, and only after a separate owner decision.

## Why this test

About 500 MES intraday rules (88 scored by hand, about 400 by the idea loop on 2010–2023) found no
edge after costs. Combinations of the best rules also failed: chosen on train, every set lost in
validation. All of those rules share one market and one holding period. Trend following across
asset classes is the best-documented futures premium. This tests it on data Algua already owns.

Prior evidence: the ETF seed `etf_tsmom_12m` (68 ETFs, mostly equities, 1995–2022) was rejected
(train Sharpe 0.32, alpha t 1.96, placebo p 0.21). Trend had a weak decade from about 2011 to 2019.

**Power.** Train covers about 12.5 years. Reaching alpha t ≥ 2 needs a Sharpe of roughly 0.57 or
more. Published trend Sharpes are 0.4–0.8 over long histories, lower since 2010. A fail is
therefore likely even if trend is real, and a fail alone does not show that it is not.

## Data

- Owned Databento GLBX.MDP3 OHLCV-1m: `ES/GC/CL/NG/6E/6J/ZN/HG.v.0`. For the S&P, ES until MES
  lists on 2019-05-06, then the MES contract files. Built by `algua lab refresh --dataset futures`
  into the lab research store (`algua/lab/futures_data.py` states the method).
- One session runs 17:00 → 16:00 Chicago time. Returns stay inside one contract. On a roll day
  without the new contract's previous close, the overnight gap is lost.
- The futures sealed window (from 2024-11-26) is never opened or written. Lab train runs to
  2022-12-01. Validation runs 2022-12-01 → 2024-11-26.

## Costs

3 bps per side on every change of position (the lab's ETF rate). At 2026 micro-contract notionals,
one tick plus fees is about 0.5–5 bps. A position held into a roll pays a round trip. The lab's
check at twice the costs applies.

## Hypotheses (2 files, 5 + 9 = 14 counted trials)

1. `fut_tsmom_12m`, from Moskowitz, Ooi & Pedersen (2012):
   - Signal: the sign of the 12-month (252-day) return.
   - Weights: inverse 60-day volatility, normalised to a gross of 1.
2. `fut_trend_1_3_12`, from Hurst, Ooi & Pedersen (2017):
   - Signal: the mean of the signs of the 21-, 63- and 252-day returns.
   - Weights: inverse 60-day volatility, normalised so that full agreement means a gross of 1.

Both parameter sets come from the papers and are fixed. The lab adds ±20% neighbours.

## Pass criteria

These are the lab's own checks, unchanged:

- causal and active;
- train net Sharpe above 0 at twice the costs;
- train alpha over ES with a Newey–West t of at least 2;
- placebo p of at most 0.05;
- a plateau across the neighbours;
- deflated Sharpe of at least 0.95 at the global lab trial count;
- validation Sharpe and alpha both positive.

There are no rescue variants. A survivor would get an independent review, and then the owner would
decide whether a sealed futures screen and an own-account desk are worth building.

## Result (2026-12-08, scored once)

The panel covers 3,732 sessions from 2010-06-07 to 2024-11-25. Before scoring I checked:

- volatilities are realistic (ES 17%, CL 40%, ZN 5%);
- each contract has the expected number of rolls per year;
- no market has missing sessions;
- cross-market correlations match known relationships.

While checking I fixed one leak: the session that ends on 2024-11-26 is in the sealed window and is
now dropped. Both rules are rejected, so the lab trial count is now 244.

| | `fut_tsmom_12m` | `fut_trend_1_3_12` |
|---|---|---|
| Train net Sharpe | 0.42 | 0.21 |
| Train Sharpe at 2× costs | 0.28 | −0.04 |
| Train alpha t over ES | 1.60 | 1.59 |
| Placebo p | 0.23 | 0.25 |
| Deflated Sharpe | 0.09 | 0.02 |
| Validation Sharpe | −0.13 | −0.50 |
| Years positive in train | 7 of 13 | 8 of 13 |

**The profit came from two years.** The 12-month rule earned almost all of its train profit in
2014 (+10%) and 2022 (+11%), at about 5% annual volatility. It lost in 2016 (−8%) and 2018 (−4%), and
it was about flat in validation.

This matches the published record of trend since 2010, so trend is not a mistake in our data. On
eight markets, though, it is a weak and lumpy premium that does not clear the placebo or the
multiple-testing bar. It is also not usable for a prop account, which must be flat every day.
There are no rescue variants.

**What a stronger test would need.** Breadth: managed-futures programs trade 50 or more markets.
That needs more data, which requires the owner's approval at a quoted price.
