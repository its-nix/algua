---
type: source
validity: provisional
owner: venture-lead
created: "2026-12-17"
updated: "2026-12-17"
sources:
  - "https://arxiv.org/pdf/2607.01550"
  - "https://bettersystemtrader.com/037-cesar-alvarez-studies-stop-losses/"
  - "https://concretumgroup.com/how-to-generate-alpha-from-rebalancing-flows/"
  - "https://curupira.dev/blog/noise-area-intraday-momentum/"
  - "https://edgelabtrading.com/blog/zarattini-intraday-momentum-nasdaq/"
  - "https://fillorkillresearch.substack.com/p/why-30-minute-qqq-momentum-works"
  - "https://github.com/mulhamfetna/trading-strategy-finder"
  - "https://kentdaniel.net/discuss/2025/HMM.pdf"
  - "https://mulhamfetna.com/projects/trading-strategy-finder/news-cpi-edge/"
  - "https://mulhamfetna.com/projects/trading-strategy-finder/orb-null-study/"
  - "https://people.duke.edu/~charvey/Teaching/656_2026/Public_Presentations_656/Harvey_LBS_seminar.pdf"
  - "https://qoppac.blogspot.com/2016/03/diversification-and-small-account-size.html"
  - "https://qoppac.blogspot.com/2026/04/annual-performance-update-year-12.html"
  - "https://research-api.cbs.dk/ws/portalfiles/portal/115326875/julian_terstegge_phd_series_14_2025.pdf"
  - "https://testedalpha.com/en/research/ssrn-4824172-spy-noise-area-intraday-momentum"
  - "https://valuelytica.substack.com/p/eom-stock-bond-reversal-strategy-part-1"
  - "https://www.edhec.edu/sites/default/files/2026-03/Scientific%20paper.%20ssrn-5122748.pdf"
  - "https://www.mql5.com/en/blogs/post/776237"
  - "https://www.quantitativo.com/p/the-derivative-payoff-bias"
  - "https://www.quantitativo.com/p/the-unintended-consequences-of-rebalancing"
  - "https://x.com/RHerman/status/2116236291851603988"
  - "https://x.com/RHerman/status/2133266408029204606"
---
**PROVISIONAL.** Outside claims logged by a research agent, not Algua results. Numbers are as the source stated them; check the source before relying on one.

# Check of seven claims against the original sources
Read 2026-12-17. "Opened" = I read the page or file myself. "My arithmetic" = computed here, not printed in the source.
bp = 0.01%. R = amount risked per trade. Sharpe = yearly return divided by yearly volatility. t = how far a result is from zero; about 2 is the usual minimum, our bar is 2.70.

## Short answer

| # | Claim | Verdict | In one line |
|---|---|---|---|
| 1 | Noise band still earns on the Nasdaq since May 2024, fails on the S&P | Holds with limits | Two opened tests plus one log are positive after costs, but none is proven on its own, all use the same price history, and the buying side looks weak |
| 2 | Multi-day trend died after 2009 on indices and currencies, survives on large-tick markets | Holds with limits | True in this one paper; no costs taken off that I could find, no independent repeat, authors run trend money |
| 3 | Slow trend needs many markets (0.35 to 0.61); Carver's 12 live years 13.8%, Sharpe 0.80 | Holds with limits | Numbers correct. The 0.35/0.61 system also contains carry, and one market is weak, not zero |
| 4 | Trading ahead of stock/bond rebalancing, Sharpe near 1 after costs | Holds with limits | Correct for 1997 to March 2023. After that: one helpful regression from the authors, one bad 2026 result. Not settled |
| 5a | Third-Friday trade made 24.2 bp after the spread | Holds with limits | Correct, 2003 to 2021 only |
| 5b | It still works on the S&P | Could not be confirmed | The only later test found shows about zero on the S&P after Sept 2023 (20 events) |
| 6 | Buying index futures before CPI pays | Holds with limits | Numbers reproduce, but 87% of the S&P profit is from the last 29 releases. 2016-2023 is about zero |
| 6b | "+$133 per event on the Nasdaq" is a CPI result | Refuted | It is CPI, jobs report and Fed decision pooled (327 events) |
| 7 | Small targets hurt breakouts; a better exit only reaches about zero | Holds with limits | Second half is well supported. First half has no opened index-futures table behind it |

**None of the seven is ready to trade. The best use of time is claim 4 (both signals) and claim 1 on our own Nasdaq data.**

---

## 1. Noise-band momentum on the Nasdaq

### What each source really says (all backtests, none is live money)

| Source | Instrument, years | Cost | Full result | After publication (May 2024) |
|---|---|---|---|---|
| Curupira, opened | Nasdaq CFD, 2013 to 20 Nov 2026 | half the quoted spread | +8.8%/yr, Sharpe 0.67, worst fall 39.4% | +12.8%/yr, Sharpe 0.87, +3.98 bp a position |
| Same | S&P CFD | same | +4.7%/yr, Sharpe 0.39 | -2.0%/yr, Sharpe -0.06, +0.05 bp |
| Fill or Kill, opened | QQQ, no leverage, 2016 to 2026 | live quotes, fees, 127 ms delay | Sharpe 1.04, t 3.16 above T-bills, worst year 2016 (-1.11) | Sharpe 1.15 |
| EdgeLab, opened, corrected 17 Dec 2026 | NQ future, June 2010 to 2 Apr 2026 | 1 bp per side | both sides: Sharpe -0.46 (2010-17), +0.69 (2018-26), and 0.05 for 2018-26 at double cost | not stated; average LONG trade since 2024 is -1.58 bp BEFORE costs |
| Algovibes (log rnk-u1Wcn2A) | NQ future, 2020 to autumn 2026 | 1 tick a fill + commission | +6.81 points, t 2.61 | +8.4 points, 549 trades |
| A GitHub user, opened (repository link removed) | NQ future, 3 extra filters | 4 ticks a round trip | profit factor 1.11 (2010-14, untouched), 1.34 (2015-22), 1.30 (2023-26) | not split |

S&P after publication, opened: a GitHub user's test Sharpe 0.39 (to March 2026, 4.8%/yr per log); TestedAlpha Sharpe 1.06-1.28 until Aug 2025, then -0.46 to Aug 2026; a second GitHub user about 0 since 2025. That GitHub user: same rule fails on S&P, Dow, Russell, gold, crude, bonds and euro.

### Why they disagree
They mostly do NOT disagree on prices. Gross gain per Nasdaq trade is 4.52 bp (Curupira) and 4.15 bp (EdgeLab, 2018-26). Algovibes' 8.4 points is also about 4 bp at recent prices (my arithmetic). The difference is five choices:

1. **Cost.** EdgeLab takes 2 bp a round trip. At Nasdaq 25,000 that is 5 points, or 20 ticks. Curupira's measured half spread was 0.20 bp per side in 2026, but 3.48 bp in 2013. So a flat 1 bp is too expensive today and too cheap in 2010-2013 (one tick at 1,900 was about 1.3 bp). Curupira 2021-26: Sharpe 1.28 at the quoted spread, 0.91 at 1 bp.
2. **Years.** Before about 2018 the rule was weak or negative once real costs are paid (EdgeLab -0.46; Curupira 2013-2020 0.24 at quoted spread). Sources that start in 2016 or 2020 skip the bad part.
3. **Exit.** EdgeLab exits only at VWAP (the day's volume-weighted average price), as a stop watched every minute; 30% winners. The others exit at the band OR VWAP, checked every 30 minutes; 37 to 41% winners. Watching every minute throws trades out early and forces a fill assumption.
4. **Fill error, found by EdgeLab itself.** Its July test sold 138 of 2,131 long trades at prices that did not exist. Fixing that and the cost cut the long Sharpe from 0.99/0.70 to 0.48/0.26.
5. **Pass rule.** EdgeLab asks each side to work alone in both halves of history and calls it a fail. The others judge both sides together.

### What the sceptic should remember
- **The side that pays has changed.** EdgeLab: longs paid and shorts lost every year before 2018; since then shorts paid, mostly in 2018 and 2022. Fill or Kill: shorts made 63.7% of the 2025-26 profit, and a long-only control lost (Sharpe -0.50). The related viewer strategy (log NrtGeVg9NTw) had +161R long, +14R short in 2010-2019. This looks like a bet on big moves, not a steady edge.
- **Not proven since publication.** Sharpe 0.87 over 2.5 years is t of about 1.4; 1.15 is about 1.8 (my arithmetic). Curupira also says neither index differs significantly from its own past (t +0.47 and -0.60). So "S&P is dead" is not proven either. (That GitHub test does call the S&P fall significant, p < 0.001, with their own test.)
- **Not six confirmations.** Every source reads the same Nasdaq path; two state the same data seller (Databento). Independent code, not independent evidence.
- **Selection.** Fill or Kill tried 6 versions; the GitHub user about 1,300 variants; Algovibes 4 markets and picked the winner.
- Fill or Kill cites a replication by another trader on micro futures that went negative in 2025-26 (Nasdaq -0.015R, S&P -0.051R). I could not find the original. Second-hand, but against the claim.
- Algovibes: no new high from April 2025 to September 2026. Curupira's 2025 was +1.8%.
- Refused: Chuk's paper (SSRN 7609644, ResearchGate 415913675), both 403. Search text only: it reports all-sample results as in-sample, and a Sharpe of -0.94 for 2010-2017 without its filter. A GitHub user's repository now returns 404.

**Belief:** medium that a small gross edge (about 4 bp) exists since 2018. Low to medium that it lasts. For us: agrees with our S&P failure; we have no Nasdaq noise-band result. Use tick-based costs by year, both exits, long and short apart, plus a same-side random-time control.

## 2. Trend after 2009 and tick size
Source: arXiv 2607.01550 (Kurth, Eisler, Rej, Bouchaud), opened, figure 11 read as an image.

- About 100 futures, 1995-2025. Sharpe before and after 2009: 5-day signal 0.84 to 0.12; 10-day 0.83 to 0.22; 20-day 0.79 to 0.27; 50-day 0.70 to 0.40. Each has an error of about 0.25.
- **Only the fastest drop is close to significant** (0.72 against a combined error of 0.36, t about 2). The 50-day drop of 0.30 is not (my arithmetic).
- Small-tick half after 2009: about zero at all speeds; the slowest is about +0.2 (read from the chart). Large-tick half: 1.0 to 1.2. When positions are weighted by liquidity, large-tick is only about 0.55 to 0.7 (read from the chart). Use that lower figure.
- "Indices and currencies died" is shown for the fast 5-day signal (figure 4). Bonds and most commodities are the large-tick group, so "tick size" and "asset class" overlap strongly. The split inside each class supports tick size but is shown as charts only.
- **Costs:** the portfolio section describes no cost deduction; the paper only estimates a Sharpe drag of about 0.1 for industry-size trading. Treat the figures as before costs.
- The split was found on the same data. It is one 2026 preprint. Two authors are from CFM, which runs trend money. I found no independent replication.
- Not a small-account result: 1.0+ is a portfolio of about 50 markets.

**Belief:** high that fast trend on indices and currencies is dead (several sources agree). Medium on tick size as the cause. For us: our 8-market trend (Sharpe 0.42 train, -0.13 validation) does not contradict it.

## 3. Slow trend needs breadth; Carver's record
Both pages opened.

- Table correct: 1 market 0.35, 2 markets 0.45, 4 markets 0.54, 8 markets 0.61, 15 markets 0.65, 37 markets 0.70.
- **It is not pure trend.** The system is three trend speeds PLUS a carry rule. The claim should say "slow trend plus carry".
- **They are rules of thumb, not a measured test.** He took the average single-market Sharpe (0.42, cut to 0.35 because newer markets flattered it) and scaled it with a measured diversification factor. It assumes all markets are equally good. Date: March 2016.
- The 8 markets are one per asset class, including Korean bonds, European volatility, Eurodollar, Mexican peso, corn, gas and platinum. Eight markets that move together would give less.
- Most of the benefit comes early: 8 markets give 87% of the 37-market figure (my arithmetic). For small accounts that can hold only one contract he takes about 20% off.
- Live record correct: mean 13.8%, volatility 17.3%, Sharpe 0.80, no risk-free rate deducted, sum of simple yearly returns. Compound rate 13.0% on his volatility-adjusted monthly table. Same 12 years: SG CTA index 0.54, AHL 0.52.
- **The error is wide:** with 12 years a Sharpe of 0.80 has an error of about 0.33, so 0.15 to 1.45 fits the data (my arithmetic). Account value is only back at its April 2024 high.
- Live system is wider than trend (carry, skew, mean reversion) and trades far more than 37 markets (102 in his 2023 post, per log). Self-reported, not audited. Sells books.
- The two sources are the same person, so they do not confirm each other.

**Belief:** high on direction, medium on the numbers. Expect 0.4 to 0.6 from 8 to 15 markets.

## 4. Trading ahead of stock/bond rebalancing
Paper opened (EDHEC copy, 2026), plus the authors' slides of 10 Feb 2026, the London Business School slides, Kent Daniel's discussion and Quantitativo's rebuild.

### What the paper supports
- S&P against 10-year note futures, 10 Sept 1997 to 17 March 2023: 10.2%/yr, volatility 9.2%, Sharpe 1.11 BEFORE costs.
- Net: one sentence only, "remains close to 1", using cost assumptions from another paper. No net table, no turnover figure.
- Without Sept 2008 to March 2009 and March 2020: 0.90. Calm markets: 3.9%/yr; stressed: 16.5%.
- The equity chart is slow in 1997-2007, jumps in 2008 and in March 2020.
- 1961-1997: both signals are statistically zero. So this is a recent effect that can change again.
- Choices made on the same data: bands averaged from 0 to 2.5% and the last-week window. Daniel's slides warn the t-value needs a correction for this, and ask why this has not faded like index inclusion and short-term reversal did.

### After March 2023: what I found
| Evidence | Result | Weight |
|---|---|---|
| Authors' Feb 2026 slides, extra column "1997-2025" | Signals do not weaken: threshold -0.369 to -0.381, month-end -0.257 to -0.285, both still significant. 418 extra days | Best sign of survival. But a pooled regression, before costs, no separate later period, no strategy return, by the authors |
| Same slides, strategy table | Still ends March 2023 although the regression was extended | The missing number is the one we need |
| Quantitativo, July 2025 | Independent rebuild Sharpe 0.94. Its chart also stops in early 2023; costs not stated | Confirms the arithmetic, not survival. Sells a course |
| Our own lab, SPY against TLT, month-end half only | Train Sharpe 0.48, validation (Dec 2022 to Dec 2024) 1.80, net | Positive, but two years has an error of about 0.7 |
| Valuelytica, SPY and TLT long-only | Sharpe 0.78 before costs over 20 years; says recent years fluctuate more | Weak, seller |
| Concretum | 7.3%/yr, Sharpe about 1 after costs, SPY and TLT; years behind a paywall | Seller; years not visible |

No test after March 2023 of the full futures rule with both signals was found anywhere.

**Belief:** high that it existed to 2023; medium that some is left; low that net Sharpe is still near 1. Plan for about 0.5. The month-end half is now widely published (several newsletters in 2025), so it is the half most likely to be crowded. The threshold half is the part nobody outside has tested separately.

## 5. Third-Friday option settlement
Opened: Terstegge's 2025 PhD version of the paper and Quantitativo's June 2025 test including its image tables.

- 24.2 bp correct: Feb 2003 to Dec 2021, S&P future, buy Thursday close, reverse Friday open, out at Friday close. Before costs 27.48, after bid/ask 24.20, t 3.47, spread of outcomes 105 bp, Sharpe 0.80, about 12 trades a year. No commission.
- Even the 2025 version still ends in December 2021, although other chapters of the same thesis use data to 2023.

**Evidence after 2021 (Quantitativo, Databento futures from 2010; publication date used 20 Sept 2023; to May 2025, 20 events):**

| Market | Overnight leg | Day leg (short wanted) | Net of 3 bp |
|---|---|---|---|
| S&P | +0.73 bp (t 0.09) | -2.57 bp (t -0.15) | about +0.3 bp (my arithmetic) |
| Nasdaq | +7.80 bp (t 0.58) | -15.11 bp (t -0.66) | +20 bp, 12 of 20 winners |

- **The strategy statistics in that post match the Nasdaq, not the S&P** (7.80 + 15.11 - 3 = 19.9, and the table says 0.20%). Its line "the edge may be alive" rests on the Nasdaq only.
- Nasdaq by year: 2022 +1.0%, 2023 +2.8%, 2024 -0.7%, 2025 to May +2.0%. All 41 events since January 2022: about +14 bp each, t 0.56 (my arithmetic). March 2020 alone was +9.1%.
- The exit time was moved from 9:20 to 9:15 only for the later period, after seeing it fail at 9:20. That flatters the later numbers.
- The post says other traders had also reported that it stopped working. Not traced.
- Fair limit: 20 events carry an error of about 19 bp, so the S&P test cannot prove the effect is gone either.

**Belief:** high for 2003-2021; low that the S&P version still pays. 12 trades a year and no 2R shape. Lower priority than claim 4. area-papers.md calls 2022-2024 "clean" unseen data; it is no longer unseen for the Nasdaq.

## 6. Long Nasdaq or S&P around CPI
Opened: the page, the project's public repository and its per-event files. I recomputed the S&P numbers from wsescpi_events_ES.csv.

- Rule: buy 5 minutes before the 08:30 New York release, stop 0.10%, target 0.40% (4R), out after 15 minutes. One-second bars; costs $52.50 (S&P) and $22.50 (Nasdaq) an event.
- **The page misleads on the Nasdaq.** +$133 (t 4.13) is CPI, jobs report and Fed decision together, 327 events. CPI alone is +$331.52 before costs (116 events); jobs report +$100.60, not significant; Fed -$4.32.
- S&P: 116 events, +$151.37, t 3.0. My recomputation matches.

**The profit is recent:**

| S&P, CPI only, net | Events | $ per event | bp per event | t (bp) |
|---|---|---|---|---|
| 2016-2019 | 40 | -8 | -1.2 | -0.5 |
| 2020-2021 | 23 | +32 | +0.7 | 0.2 |
| 2022-2023 | 24 | +75 | +4.0 | 0.7 |
| **2016-2023** | **87** | **+25** | **+0.7** | **0.35** |
| **2024 to July 2026** | **29** | **+529** | **+17.1** | **3.6** |

87% of all net dollars come from the last 29 releases. In bp, which removes the growth of the index, the full-period t falls from 3.0 to 2.3, under our 2.70. "Both halves positive" on the page is true in dollars before costs, and hides this.

- **How it was found.** The registered main test (trade both directions) FAILED (p 0.09). The long side passed a second, stricter registered rule across 54 cells. The S&P CPI version was a slice noticed afterwards on used data. Its planned fresh test on the Dow was declared void by its own data rule (Dow later +$107.64, t 3.15, descriptive).
- The search covered 612 market and news pairs, then 661 more.
- **Nasdaq, S&P, Dow and Russell are not four confirmations.** Same releases, same seconds; Nasdaq to S&P correlation 0.78.
- **Fills decide it.** Trades end within seconds of the release. If each stop hit after the release slips 5 bp more, the S&P net falls to 2.7 bp (t 1.2); at 10 bp more, to 0.6 bp (t 0.25) (my arithmetic). Worst measured Nasdaq stop was 2.1 times the planned risk.
- Independent support: none found for this trade. The known announcement premium (Savor and Wilson, 1958-2009, search text only) is general and mainly about whole days.
- Paper only: the project's own documents say no live orders. The author sells mentoring and validation.
- Funded account: area-funded.md notes that FTMO dislikes opening trades around major news to play the gap. Ask FTMO before spending time here.

**Belief:** high that the files say this; low that it is a lasting edge. It is a bet that inflation days keep being good for stocks. About 12 events a year.

## 7. Targets and exits on breakouts

| Evidence | Says | Checked |
|---|---|---|
| Herman, Nasdaq, 4,092 breakouts | Average profit factor 0.96 (2015-21), 0.98 (2022-26) after costs | Post text opened |
| Herman, 15 exits: hold to close 1.01/1.02, 3R 1.00/0.99, 1R 0.94/0.97, 0.6R 0.93/0.95 | Near targets worse | **Not verified.** The post is only a link; the numbers come from a search index |
| Alvarez, US stocks 2005-2015, no costs | No stop 164R; stop only 607R; stop plus target about 500R, best at 4:1 or 5:1; tight trailing stop about -80R | Opened. Stocks held up to 6 months |
| QuantConnect forum member, Nasdaq opening range, same entries | Hold 0.218R, Sharpe 0.84; break-even after 1R 0.194R, 0.85; trailing by 1R 0.104R, 0.48 | Results file opened. No fixed target tested. 2020-2026 only; same entry rule lost in 2015-2019 (per log) |
| Krueger, 66,511 index breakouts | Trailing +0.082R (t 16.4), hold +0.053R (t 3.4), quick candle exits -0.007 to +0.025R, after costs | Opened. No fixed target tested; setups not named; 5-minute steps can flatter a trailing stop |
| Fetna, 225 breakout versions | Median -0.01 tick before costs, none passed, 3 exit rules | Opened |
| Viewer strategy (log vP9YNnrftiA) | Stop plus close exit better than trailing in 2020-26, worse in 2010-19 | Log only |

- **"A better exit only reaches about zero" holds for plain breakouts.** Krueger is the main counter-example (+0.05 to +0.08R), but the same author's test of a plain Nasdaq opening-range rule is +0.002R net (per log).
- **"Small targets hurt" is likely but weakly proven for index futures.** The only direct index table is the unverified one. The gap there (0.94 to 1.01) is small.
- **The sources conflict on trailing stops:** Krueger says best, the QuantConnect member says it halves the result, Alvarez says bad. So no exit is best in general. What agrees: very quick exits are worst.
- A FAR target is not shown to hurt: Alvarez's best was 4 to 5 times the stop, a GitHub user's surviving Nasdaq rule uses a target 6 times its stop, and 3R was about equal to holding. So the owner's 2R minimum is safe as a floor, not as a cap.

**Belief:** medium to high. For us: removing the fixed target would not have rescued the 41 ideas, because they had no edge before costs. Compare exits on identical entries, fixed in advance, over old and new years.

---

## Corrections to the other logs
1. area-x-method.md B9: "+$133 an event" on the Nasdaq is not CPI. It is three releases pooled.
2. area-papers.md source 22: 2022-2024 is no longer untested; see claim 5.
3. area-papers.md source 21: the authors now show a regression to 2025; the strategy table still ends March 2023.
4. area-papers.md source 1: the Nasdaq result is now backed by a second opened test (Fill or Kill) and a GitHub user's three-filter version, on the same price history.

## What Algua should take from this (findings only)
1. Two tests are worth a registration: the rebalancing pair with BOTH signals reported apart, and the Nasdaq noise band with the original exit. Expect net Sharpe near 0.5, not 1.
2. Charge Nasdaq costs in ticks by year. A flat bp cost changes the verdict by itself.
3. Always print results in bp or R and by period. Dollar totals on a rising index made CPI look stronger (t 3.0 against 2.3).
4. Put the third-Friday and CPI trades on a watch list. Both have 12 events a year and the proof will take years.
5. **Sealed years are no longer blind for these ideas.** These public pages already show results after our seal dates (26 Nov 2024 futures, 1 Dec 2024 lab), and I read and re-cut the public CPI event file to July 2026. I did not open any of our own sealed data. The owner should decide how such ideas get a fair exam; results from now forward are the cleanest.

## Refused or not reached

## Source links
1. https://curupira.dev/blog/noise-area-intraday-momentum/ ; https://fillorkillresearch.substack.com/p/why-30-minute-qqq-momentum-works ; https://edgelabtrading.com/blog/zarattini-intraday-momentum-nasdaq/ ; https://testedalpha.com/en/research/ssrn-4824172-spy-noise-area-intraday-momentum
2. https://arxiv.org/pdf/2607.01550 (table 1, figures 4 and 11, appendix F)
3. https://qoppac.blogspot.com/2016/03/diversification-and-small-account-size.html ; https://qoppac.blogspot.com/2026/04/annual-performance-update-year-12.html
4. https://www.edhec.edu/sites/default/files/2026-03/Scientific%20paper.%20ssrn-5122748.pdf (section 4, table 6) ; https://www.edhec.edu/sites/default/files/2026-03/slides_EDHEC_Michele%20Mazzoleni%20(1).pdf (backup slide 31, 1997-2025) ; https://people.duke.edu/~charvey/Teaching/656_2026/Public_Presentations_656/Harvey_LBS_seminar.pdf ; https://kentdaniel.net/discuss/2025/HMM.pdf ; https://www.quantitativo.com/p/the-unintended-consequences-of-rebalancing ; https://valuelytica.substack.com/p/eom-stock-bond-reversal-strategy-part-1 ; https://concretumgroup.com/how-to-generate-alpha-from-rebalancing-flows/
5. https://research-api.cbs.dk/ws/portalfiles/portal/115326875/julian_terstegge_phd_series_14_2025.pdf (table 2.14) ; https://www.quantitativo.com/p/the-derivative-payoff-bias
6. https://mulhamfetna.com/projects/trading-strategy-finder/news-cpi-edge/ ; https://github.com/mulhamfetna/trading-strategy-finder (docs/WS-ESCPI-FULL-RECORD.md, docs/WS-NEWS3-REPORT-M3-the-straddle-verdict.md, wsescpi_events_ES.csv)
7. https://x.com/RHerman/status/2133266408029204606 ; https://x.com/RHerman/status/2116236291851603988 ; https://bettersystemtrader.com/037-cesar-alvarez-studies-stop-losses/ ; https://www.mql5.com/en/blogs/post/776237 ; https://mulhamfetna.com/projects/trading-strategy-finder/orb-null-study/
