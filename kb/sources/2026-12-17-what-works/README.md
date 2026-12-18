---
type: source
validity: provisional
owner: venture-lead
created: "2026-12-17"
updated: "2026-12-18"
sources:
  - "findings-works.md"
  - "logs/check-claims.md"
  - "logs/check-funded.md"
  - "https://qoppac.blogspot.com/2026/04/annual-performance-update-year-12.html"
---
# What works and what does not: outside research, round 1 (2026-12-17)

**PROVISIONAL.** Outside claims gathered by research agents, not Algua results. Nothing here passed an
Algua test.

**Bottom line: most plain same-day price patterns, where all 41 of our tested ideas came from, fail after
costs for others too** (see [findings-does-not-work.md](findings-does-not-work.md); the
opening-range and noise-band cases are checked in [logs/check-claims.md](logs/check-claims.md)). A few same-day results are reported to survive costs (see the works findings). Four
leads look better than what we tested, and none is proven. Lead 1 is itself a same-day trade; what sets it
apart is that it has no profit target.

## What was read

- 79 videos: 52 from Algovibes and 27 from other channels and podcasts. 35 rest on the full spoken text
  (speech recognition on our server) or on-screen tables; the other 44 rest on partial captions found through
  search, because YouTube refused the download. Each log says which.
- Research papers, live-money track records, funded-account rules and posts on X. Reddit refused all automated
  access, and most X posts could not be opened to check.
- 394 findings, sorted by verdict: works (28, [findings-works.md](findings-works.md)), mixed (143,
  `findings-mixed.md`), does not work (121, [findings-does-not-work.md](findings-does-not-work.md)) and
  method (102, [findings-method.md](findings-method.md)). The per-source logs (one per video, plus topic logs)
  stay in the private research store, by the owner's decision of 2026-12-18; only three logs are published:
  [logs/area-funded.md](logs/area-funded.md), [logs/check-funded.md](logs/check-funded.md) and
  [logs/check-claims.md](logs/check-claims.md).

This round is imported in parts to keep each review small; `findings-mixed.md` comes in the next part. Transcripts, captions, video frames and the agents' working files (`t/`, `g/`,
`w/`, `shots/`, `calc/`, `funded/`, including scripts such as `funded/bin/exact.py`, named in some logs) are third-party content or scratch work and stay
outside this repository. A path such as `logs/<id>.md`, `g/<id>.txt`, `results/...` or a script named inside
a finding points to that private store, not to this folder; a `docs/research/...` path is in the Algua
repository root, outside `kb/`. People who are not public figures are named by role only,
and links to their forum posts and comments are removed; Collective2 links stay because they are commercial
signal listings.

## What does not work

The numbers below are in the findings pages, most of them in
[findings-does-not-work.md](findings-does-not-work.md) and the rest in `findings-mixed.md` (next part).
Findings overlap: the same source often appears in several, so the counts are not independent results.
A few findings compare an outside claim with one of Algua's own results; those name the `docs/research`
note they come from.

- **Popular strategies:** none of the 100 most-viewed YouTube strategies held up when Algovibes re-tested them
  (904,349 trades). On 1- to 3-minute charts none of 22 made money after costs.
- **Plain opening-range breakout with a fixed target:** it fails for others too, once costs or unseen years
  are included. Nasdaq variants with no target, held to the close, are lead 1.
- **Mass searching:** of 3.2 million backtests, 2 survived, and the author would trade neither.
- **Better exits on a weak entry:** the result only rises to about zero.

## The four leads

| Lead | Evidence | Main problem |
|---|---|---|
| Nasdaq trend, same day, no profit target | About +0.19 R per trade after costs over 1,020 trades (2020 to 2026); also positive 2010 to 2019 | Coin-flip directions also made money in 2020 to 2026 (median +60 R), so the excess over random is about 0.13 R per trade ([findings-method.md](findings-method.md)). Worst losing stretch 21 R, so risk about 0.25% per trade |
| Trading ahead of funds that rebalance stocks and bonds | About 10% a year, Sharpe 1.11, 1997 to 2023, before costs | After costs only one sentence ("close to 1"), no table. No full test found after March 2023 |
| Selling USDJPY at the 9:55 Tokyo fix on payment days | 2016 to 2026: +2.35 pips a trade after spread and slippage, +1.65 after a 0.7-pip commission (about +0.14 R); a second price source gives +3.49 pips before costs, 2020 to 2026 | The margin after costs is small; 2026 was the weakest year (+1.66 pips before costs); wins only 1.2 times losses |
| Slow trend across many markets | Best live record found: 13.8% a year over 12 years, self-reported | Needs far more markets than we own; our 8-market version failed |

## What it changes for Algua

The lessons drawn from this round are in the [lessons](../../README.md#index) of the knowledge base. Changes
proposed to the owner on 2026-12-17 and still open: stop same-day pattern ideas; require at least +0.10 R per
trade after costs and about 150 trades a year (the later funded check, `logs/check-funded.md`, suggests
+0.15 R to +0.20 R); add random-entry and buy-and-hold checks; assume live results
are half the backtest; and find a final exam for markets and holding periods we hold no sealed data for.

## Corrections

Captured logs are never edited; later checks correct them here.

- `logs/check-funded.md` corrects `logs/area-funded.md`: "the daily limit never binds" holds only at one
  trade a day, and the 57% pass rate at 160 trades a year is for phase 1 only (both phases inside a year is
  about 28%). Its goal of +0.10 R per trade is also superseded: check-funded suggests +0.15 R to +0.20 R.
  Use check-funded's numbers. The files these two logs name are not published: `calc/ftmo_exact.py` and
  `calc/out.json` (check-funded), and the raw pages in `funded/html/` and the scripts `funded/bin/exact.py`
  and `ex2.py` (area-funded).
- `logs/check-claims.md` corrects several video logs; its table lists each claim and verdict. One example:
  "+$133 per event on the Nasdaq" pools CPI, the jobs report and Fed decisions, not CPI alone.
- `findings-works.md` says the stock/bond rebalancing trade had "a Sharpe near 1 after costs".
  `logs/check-claims.md` shows the 10.2% a year and Sharpe 1.11 are before costs; the after-cost figure is
  one unsupported sentence in the paper.
- `findings-works.md` lists Rob Carver's live record several times, from different logs. It is one record,
  not independent confirmations, and its drawdown figures differ by log (-19.4% in 2016/17, -17.2% in
  2017/18, about -17% in 2024) because they are for different years. Its suggested size for a funded
  account also varies by log ("roughly halving", "well under half", "roughly a third" of his risk): the
  smallest, about a third, is the safe reading for a 10% total loss limit.
- In `logs/check-claims.md` the "Refused or not reached" section is empty: its rows quoted a report the
  author withdrew and were removed before publishing.

## Sealed years

Algua's sealed exam years start on 2024-11-26 for futures and 2024-12-01 for the lab (AGENTS.md rule 3).
Many outside results here cover those years. Publishing them is deliberate: they are other people's
results. An idea built from them treats its sealed years as already seen and needs a forward test instead. The
supervising agent attaches that label to any brief it builds from this knowledge base.

## Limits

- Every number is the source's own. Agents checked the strongest claims against the original pages, and most
  were accurate only for the years shown.
- Sellers sell: many authors earn from courses, software or communities, and each log notes it.
- The 44 caption-only logs are partial and capped at medium confidence.
