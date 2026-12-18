---
type: source
validity: provisional
owner: venture-lead
created: "2026-12-18"
updated: "2026-12-18"
sources:
  - "check.md"
  - "https://arxiv.org/abs/2607.01550"
  - "https://ftmo.com/en/trading-objectives/"
---
# New sources: outside research, round 2 (2026-12-18)

**PROVISIONAL.** Outside claims gathered by research agents, not Algua results. Nothing here passed an
Algua test.

**Bottom line: the four leads from round 1 all got weaker or narrower, and the funded account limits what
can be traded.** Slow trend still has the best record, but since 2009 it kept a Sharpe of about 0.4 before
costs. The markets that still trend are mostly bonds and commodities: none of the five funded CFD firms
re-checked (FTMO, PipFarm, FundedNext, BrightFunded, The5ers) lists a bond, and commodities are offered only in part (FTMO's symbol list, as counted by a research agent and not re-checked: 4 energy, 9 metal and 7 soft contracts).

## What was read

Thirteen research agents read blogs (Quantocracy's links, Robot Wealth, Allocate Smartly, Newfound, Alpha
Architect through reposts, Ernie Chan, Rob Carver), research papers (AQR, Man AHL, CFM, the Fed, the BIS,
the NY Fed), Quantpedia, funded-firm rule pages and price lists, six podcast episodes transcribed on our
server from the shows' public audio, and the latest Algovibes gold video. 219 findings: works (25,
`findings-works.md`), mixed (78, [findings-mixed.md](findings-mixed.md)), does not work (55,
`findings-does-not-work.md`) and method (61, [findings-method.md](findings-method.md)). The works and
does-not-work pages come in the next part, with this round's lessons. Findings overlap, so the counts are not independent results. The "For Algua" line of a finding compares it
with Algua's own results as the agents' brief gave them; one figure from that brief, -0.086 R per trade after
costs for the 41 same-day ideas, is not in a published note (the published retest gives +0.6 R per idea over
five years before costs).
A checker re-read the original sources for the 29 claims that would change a decision:
[check.md](check.md).

Not published here: the per-source logs, the transcripts, and an audit of Algua's own funnel that compared
it with a private methodology playbook. What that audit found in our code is written up from the code
itself under `docs/research/`. People who are not public figures are named by role only; YouTube channels, blogs and newsletters that publish under a brand (for example BryanGeekTests, YuRa Trading, EdgeLab) are named as publishers.

## What changed for the four leads

| Lead | Round 2 | Main reason |
| --- | --- | --- |
| 1. Nasdaq same-day trend, no profit target | Weaker | Trend in stock indexes faded most after 2009; a real-money intraday S&P program (a tail-hedge design, not the same rule) lost 23% in 2024 and 52% in 2025; in the noise-band rebuild the long side loses before costs since 2024, and its full result depends on the cost assumed |
| 2. Trading ahead of month-end stock and bond rebalancing | Narrower | The bond effect holds (10-year futures, last 5 days of the month, +0.22% a month, 1990-2018, before costs), but none of the five funded CFD firms re-checked lists a bond |
| 3. Tokyo 9:55 USDJPY fix on payment days | Weaker | Non-financial FX turnover in Japan fell 32.8% (2022 to 2025; all such FX, not payment-day flow alone); a sold robot fell from profit factor 1.84 in its backtest to 0.98 in the last two years of its demo record; costs near the remaining edge |
| 4. Slow trend and carry over many futures | Still the best, smaller | Sharpe about 0.4 before costs after 2009 for one plain 50-to-200-day signal over about 100 futures (a blended trend index with several speeds did better, about 0.77 after costs in 2010-16, `check.md` row 8b); sources differ on the capital a futures version needs, from about $100,000 as a bare minimum to $0.7 million (idealised) or $1 million to $1.4 million (in practice) for ten sectors at 8% volatility; FTMO charges an overnight financing on a long index position, about 7% to 8% a year at the index levels the agent assumed (the points per lot are exact) |

## Other results worth keeping

- Plan live profit at about half of a clean backtest and nothing for fast patterns; plan losses from the
  backtest, which carry over better.
- Calendar effects that lasted have a forced flow behind them; plain date effects keep fading. One cheap new
  test: long 10-year Treasury futures in the 3 days around Fed statements, against random windows.
- Hold every strategy that passes rather than picking among them: among about 50 trend funds, holding all
  beat both a hindsight and an honest pick of 10.
- A one-day delay barely hurts a slow futures system, so adding one is a cheap stress test for multi-day ideas.
- Cap any one sector: strategies that look unrelated on one market can all fire together on a bad day.
- A gold trend strategy shown by Algovibes kept about half of its backtest profit once trades closed through
  real resting orders instead of at the next open, its real stop sat near 3R rather than the planned 1R, and
  almost all of what was left came from the 2023 to 2026 gold rise. Three checks for our own tests follow:
  fill through real orders, measure the worst trade in R, and set a minimum stop distance (an independent
  rebuild lost 69 times its planned risk on one trade with a tiny stop).

## Corrections

One claim was wrong: a research agent read the CFM trend paper's large-tick against small-tick split as slow
against fast trend, and the checker corrected it. Many claims that hold were narrowed, and the checker judged
those caveats to matter more than the one error. The checker also narrowed other claims (FX fixes, a fund Sharpe after fees, the
noise-band rebuild's cost sensitivity, the bond-CFD count, the FOMC yield windows, the funded firms' daily
loss basis, the FTMO financing percentages and one backtest-to-live slope) and could not check one firm's bot
ban, whose help pages refused access. Each such finding carries a "Checked" line, on the pages of this part or on the works
and does-not-work pages that follow; [check.md](check.md) has the full table, and a few of its rows rest on private logs that cannot be re-checked from here.

## Sealed years

Many of these sources cover years after 2024-11-26, which Algua keeps sealed. Idea-writing agents must not
read this folder, and a test built from a result here says that its sealed years are no longer blind.
