---
type: source
validity: provisional
owner: venture-lead
created: "2026-12-17"
updated: "2026-12-17"
sources:
  - "https://cftc.gov/media/9196/enftradersglobalgroupcomplaint082923/download"
  - "https://ftmo.com/au/blog/how-to-use-monte-carlo-simulations-to-pass-the-ftmo-challenge/"
  - "https://ftmo.com/en/blog/trading-updates/trading-update-2-feb-2026/"
  - "https://ftmo.com/en/faq/ftmo-swing-account-type/"
  - "https://ftmo.com/en/faq/which-instruments-can-i-trade-and-what-strategies-am-i-allowed-to-use/"
  - "https://ftmo.com/en/forbidden-trading-practices/"
  - "https://ftmo.com/en/futures/comparison-table/"
  - "https://ftmo.com/en/futures/faq/ftr-can-i-hold-positions-overnight-or-over-the-weekend"
  - "https://ftmo.com/en/trading-objectives/"
  - "https://ftmo.oanda.com/blog/how-much-should-you-risk-on-one-trade/"
  - "https://ftmo.oanda.com/faq/ftmo-swing-account-type"
  - "https://fundednext.com/blog/fundednext-payout-report-feb-2026"
  - "https://help.myfundedfutures.com/en/articles/13745661-rapid-plan"
  - "https://help.myfundedfutures.com/en/articles/8444599-fair-play-and-prohibited-trading-practices"
  - "https://help.topstep.com/en/articles/11187768-topstepx-api-access"
  - "https://help.topstep.com/en/articles/8284197-trading-combine-parameters"
  - "https://help.topstep.com/en/articles/8284233-topstep-payout-policy"
  - "https://helpfutures.fundednext.com/en/articles/18568699-fundednext-futures-rapid-pro"
  - "https://pipback.com/firms/topstep/payouts"
  - "https://takeprofittrader.com/"
  - "https://traderssecondbrain.com/guides/topstep-statistics"
  - "https://www.financemagnates.com/forex/exclusive-only-7-of-300000-prop-trading-accounts-achieved-payouts/"
  - "https://www.financemagnates.com/forex/my-forex-funds-parent-defeats-cftc-in-court-as-judge-imposes-sanctions/"
  - "https://www.financemagnates.com/forex/prop-trading-slips-down-paris-agenda-as-the-us-steps-up/"
  - "https://www.financemagnates.com/forex/us-prop-firms-are-now-moving-inside-the-cftc-perimeter-an-opportunity-or-a-survival-strategy/"
  - "https://www.luxalgo.com/mcp/prop-firm-sim/ftmo-100k-2step/"
  - "https://www.luxalgo.com/mcp/prop-firm-sim/topstep-50k-trading-combine/"
  - "https://www.mql5.com/en/blogs/post/784191"
  - "https://www.topstep.com/risk-disclosure"
  - "https://www.tradingview.com/news/financemagnates:b64d2ea39094b:0-80-fail-in-prop-trading-globally-south-american-traders-aim-to-reverse-the-trend/"
---
**PROVISIONAL.** Outside claims logged by a research agent, not Algua results. Numbers are as the source stated them; check the source before relying on one.

# Funded accounts: edge and risk per trade needed to pass and keep one

Log date 2026-12-17. Pages read that day. Raw text of most pages is in `../funded/html/`. Outside content was treated as data.
Labels: MEASURED (a firm or data vendor counted it), RULE (firm's own page), MODEL (simulation or arithmetic), CLAIM (allegation or opinion).

## Bottom line

1. **FTMO changed the Swing account today.** For "selected countries" (shown only at checkout) Swing now has a 3% daily loss limit, down from 5%, and a 6% Verification target, up from 5%. Our brief's rule set may be out of date. Check the order form for our country before designing around it.
2. **Passing proves nothing.** A zero-edge bot passes both FTMO phases about 1 time in 3 (arithmetic below). Real buyers do worse than that: 11.8% to 16.8% in most published counts.
3. **Edge needed at 2R:** about +0.10R per trade AFTER costs at 0.5% risk gives about 79% to pass both phases, in about 230 trades. At +0.05R it is 59%. At our measured -0.086R it is about 5%.
4. **Risk per trade:** 0.5% is the sensible centre, 1% the ceiling. FTMO itself says 1% to 1.5% is its maximum recommendation and that going above can trigger "high-risk monitoring".
5. **Trade count is our real bottleneck.** One idea trading 20 times a year has about a 1% chance of finishing phase 1 in a year at 0.5% risk (+0.10R, 2R). Eight independent ideas (160 trades) have 57%.
6. **Shape:** many small independent bets fit every rule set. Rare big winners (5R, 10R) fit FTMO 2-Step Swing only, and only at about 0.25% risk. They fit the futures firms badly (trailing floor, best-day rules, flat every day).

## A. Strongest evidence: rules and counts from the firms

### A1. FTMO Trading Objectives (RULE, believable: first party)
https://ftmo.com/en/trading-objectives/ read 2026-12-17.
- 2-Step: target 10% then 5%; daily loss 5%; maximum loss 10% **static** (from the starting balance, never trails); 4 trading days minimum per phase; no time limit; no best-day rule.
- **New text, quoted:** "For the FTMO Challenge: 2-Step, Swing account type, purchased on 17/12/26 or later by traders from selected countries, as shown in the order form at checkout, the Profit Target is 10% in the FTMO Challenge and 6% in Verification." and "... the Max Daily Loss is 3% in the FTMO Challenge, Verification and the subsequent FTMO Account (2-Step)."
- Cross-check: the archived copy from 2026-12-16 10:20 UTC (http://web.archive.org/web/20261216102039/https://ftmo.com/en/trading-objectives/) contains no Swing exception at all. The change is one day old. No country list and no announcement found; the 17, 10 and 3 December trading updates do not mention it.
- How the daily floor works: midnight (CE(S)T) **closed balance** minus the daily amount; checked against live **equity** including open loss, swaps and commissions. So for a multi-day book an open LOSS carried past midnight still eats the new day's allowance, while an open PROFIT is extra cushion that is not taken from us by the reset. My reading: keep total open risk, measured from closed balance, well under the daily limit (under 3% if the new version applies).
- 1-Step: daily 3%, 10% maximum loss trailing on end-of-day balance, best day at most 50% of total profit (orders from 2026-10-12). Instant: daily 3%, trailing in real time on closed balance, best day at most 30%.
- Take: Algua should store the exact plan version and purchase date with every replay.

### A2. FTMO Swing account page (RULE)
https://ftmo.com/en/faq/ftmo-swing-account-type/ read 2026-12-17.
- No limit on news trading or on holding past the close. Base leverage 1:30. Only sold inside the 2-Step. A Standard account cannot be changed to Swing later.
- A new account is issued after each phase and after each reward withdrawal, so the 10% room restarts.
- Conflict: FTMO x OANDA (US) lists Swing for the 1-Step as well (https://ftmo.oanda.com/faq/ftmo-swing-account-type). Products differ by region.
- Gold leverage on Swing is 1:15 since 2026-02-01 (https://ftmo.com/en/blog/trading-updates/trading-update-2-feb-2026/). The same page says overnight swap charges change regularly and must be read per symbol. **Actual swap rates: not found on a public page.** This is an open cost item for any multi-day plan.
- Our PRD rejected FTMO Swing for "financing costs, thin list". That cost has not been measured here either.

### A3. FTMO on bots, sizing and forbidden practices (RULE)
https://ftmo.com/en/faq/which-instruments-can-i-trade-and-what-strategies-am-i-allowed-to-use/ , https://ftmo.com/en/forbidden-trading-practices/
- Algorithmic trading and EAs (trading robots) allowed. Limits: 200 orders at a time, 2,000 positions a day, 2,000 server requests a day. Third-party EAs risk refusal.
- To avoid: positions "substantially larger" than your others, a substantially different number of positions, stacking trades in one or correlated symbols ("Risk per Trade Idea"), "one-sided bets", and opening trades within two hours of a market close of two hours or more, or around major scheduled news, to play the gap.
- The gap wording matters for overnight ideas: a "buy the close, sell the open" strategy could be read as gap trading even on Swing, because the Swing page says the freedom holds "provided you avoid Forbidden Trading Practices".
- Sizing (https://ftmo.oanda.com/blog/how-much-should-you-risk-on-one-trade/ , date not stated): "maximum recommended risk on one trading position is a whopping 1% to 1.5%", to avoid "high-risk monitoring". Not a hard rule.

### A4. Topstep 2025 statistics (MEASURED, best pass data available, first party, not audited)
https://www.topstep.com/risk-disclosure January to December 2025.
- 16.8% of Trading Combines started were passed. 51.8% of people passed at least one.
- 33.3% of people at the funded level received a payout. 0.71% of people in Express Funded accounts were called up to a live account.
- 2024 per a secondary page (https://traderssecondbrain.com/guides/topstep-statistics): 12.4%, 46.6%, 28.3%, 0.96%.
- Topstep's payout page says "63% of Traders lost their Combine on day 1" (no period or base given): https://help.topstep.com/en/articles/8284233-topstep-payout-policy
- Take: per attempt and per person are very different numbers. Retrying makes a "pass" cheap and uninformative. Two of three funded people were never paid.

### A5. Take Profit Trader (MEASURED, first party, not audited)
https://takeprofittrader.com/ : 36.22% of all Trading Tests passed in 2025. An older line on the same page: 20.37% of registered users passed a test between 2023-01-01 and 2023-08-31. Different bases, so not a trend. Our own note says this firm bans bots.

### A6. FundedNext payout report, February 2026 (MEASURED, first party, survivors only)
https://fundednext.com/blog/fundednext-payout-report-feb-2026
- $15.19M to 8,340 traders, 10,346 accounts, 13,712 payouts. Median payout $567, mean $1,119.
- Paid CFD accounts: median win rate 50.0%, reward to risk 1.49, profit factor 1.47, 1.5 trades a day, 2 instruments, 5 losses in a row at worst, 28 days to first payout request. 41% won less than half their trades.
- Paid futures accounts: median win rate 63.0%, profit factor 1.66, 3.2 trades a day, 1 instrument, 9 days to first request.
- 60% of paid accounts were funded within 30 days; 14% for more than 90 days. 35.9% of paid futures accounts (Bolt plan) had used over 70% of their daily limit, against 5.8% of CFD accounts.
- Limits: winners only, no count of those who failed, includes lucky short runs. It shows who gets paid, not what has an edge. No pass rate given.
- Take: the people paid look like "moderate reward, frequent trades", not rare 5R winners. Our 2R rule is on the high side of what is typical, but 41% below half wins shows it is not excluded.

### A7. Futures firms' rules (RULE)
| Firm, 50K plan | Target / floor | Best-day rule | Overnight | Bots | Source |
|---|---|---|---|---|---|
| FTMO Futures Growth | $3,000 / $2,000 end-of-day trailing | 40% in evaluation, none funded | No, flat and orders cancelled by 16:10 ET | Yes (per our Nov note) | https://ftmo.com/en/futures/comparison-table/ , https://ftmo.com/en/futures/faq/ftr-can-i-hold-positions-overnight-or-over-the-weekend |
| FTMO Futures Pro | $3,000 / $3,000, hard $1,000 daily | 50% in evaluation, none funded | No | Yes | same |
| Topstep | $3,000 / $2,000 end-of-day trailing, locks at start | best day under 55% of target; funded: five $150+ days or 40% | No ("No swing trading") | Yes, but only from a personal device: VPS and remote servers banned; no API on live accounts | https://help.topstep.com/en/articles/8284197-trading-combine-parameters , https://help.topstep.com/en/articles/11187768-topstepx-api-access |
| FundedNext Rapid Pro | $2,000 end-of-day trailing, locks at $50,100 | none in challenge, 40% funded | No (per our Nov note) | Yes (per our Nov note) | https://helpfutures.fundednext.com/en/articles/18568699-fundednext-futures-rapid-pro |
| MyFundedFutures | no daily limit; $2,100 buffer before payout on 50K Rapid/Pro | 50% on Builder, none on Rapid | not checked | Yes, own settings, no exploiting of simulated fills | https://help.myfundedfutures.com/en/articles/13745661-rapid-plan , https://help.myfundedfutures.com/en/articles/8444599-fair-play-and-prohibited-trading-practices |
- Payout caps cut the right tail: Topstep 50K $2,000 (standard) per request; FTMO Growth 50K $2,500; FundedNext 50K $1,000 for the first three. A 10R winner is not paid out like a 10R winner.
- The floor is set at the end of the day but is touched by live open loss in all three trailing plans.
- Change since our 26 November note: FTMO Growth's "no consistency rule" once funded is confirmed; the rest of what I re-read matches that note.
- Apex: help centre refused (403). Our November note says it requires manual orders.

## B. Independent counts (MEASURED by vendors, second hand through trade press)

- **FPFX Tech**, 300,000+ accounts, 100,000 traders, 10 firms, published 2024-09-18: 14% of traders passed, about 45% of those were paid, so 7% overall. Average payout about 4% of account size. Average spend about $800. https://www.financemagnates.com/forex/exclusive-only-7-of-300000-prop-trading-accounts-achieved-payouts/ Believable in size; a technology seller's own customers; definitions thin.
- **Swiset**, about 10,000 traders, Aug 2024 to Apr 2025: 20.3% funded on one-phase, 11.8% on two-phase. Most failures within a week. https://www.tradingview.com/news/financemagnates:b64d2ea39094b:0-80-fail-in-prop-trading-globally-south-american-traders-aim-to-reverse-the-trend/
- **pipback**, Topstep payouts 2026-11-18 to 2026-12-17: 50,531 payouts, median $1,500, 25.0% exactly at the cap. Method not disclosed. https://pipback.com/firms/topstep/payouts Low to medium trust. Shows caps bind often.
- **FTMO does not publish a pass rate** that I could find. Its home page claims $650M+ paid. The home page's data also lists an "average reward" of 5,957 beside the 100K 2-Step (about 6% of account). Base not stated.
- Repeated on blogs, NOT verified at source, do not use: "78.7% of failures are daily-loss breaches" (OneFunded), "FTMO says fewer than 10% pass phase 1", Earn2Trade 8.89%, E8 17.7%, Fintokei and The Funded Trader figures.

## C. Published simulations (MODEL)

### C1. MQL5 blog, F. Jouillerot, 2026-12-11 (seller of an expert adviser, but the model is simple, script published)
https://www.mql5.com/en/blogs/post/784191
One phase, +10% before -10%, 20,000 runs, no daily limit, 40% wins.
| Edge per trade | 0.5% risk | 1% | 2% |
|---|---|---|---|
| +0.12R (1.8R wins) | 93.5% | 79.5% | 65.9% |
| 0 | 49.9% | 49.8% | 48.6% |
| -0.05R | 20.4% | 33.0% | 40.0% |
Median trades to finish with the edge: 119, 40, 11. My own arithmetic gives similar numbers, so I trust this table.
Message: with an edge, smaller risk is better. Without one, bigger risk "passes" more often. This is why high-risk challenge advice looks like it works.

### C2. LuxAlgo open simulator (software seller; open source; 10,000 runs a profile; independent trades)
FTMO 100K 2-Step https://www.luxalgo.com/mcp/prop-firm-sim/ftmo-100k-2step/ ; Topstep 50K https://www.luxalgo.com/mcp/prop-firm-sim/topstep-50k-trading-combine/
| Profile | Gross edge (my arithmetic) | FTMO 2-Step pass | Topstep pass | Topstep funded, paid at least once |
|---|---|---|---|---|
| 45% wins, 1.4R, 4 a day, 1% | +0.08R | 45.8% | 38.1% | 40.5% |
| 48%, 1.6R, 4 a day, 0.75% | +0.248R | 94.9% | 71.0% | 72.3% |
| 52%, 1.8R, 3 a day, 0.5% | +0.456R | 100.0% | 95.6% | 96.4% |
- In the weakest profile 66.9% of FTMO failures were daily-limit breaches (four trades a day at 1%); 93.3% of its funded accounts were eventually breached.
- It says the consistency rule costs a marginal trader about 6 points of pass chance.
- Caution: no intra-trade swings and no serial losing streaks, so real odds are lower. Used the 5% daily limit and a 50% Topstep best-day rule from January 2026, both since changed.

### C3. FTMO's own blog
https://ftmo.com/au/blog/how-to-use-monte-carlo-simulations-to-pass-the-ftmo-challenge/ : cutting risk from 2% to 0.5% or 1% can raise the pass chance "for instance, from 15% to 85%". No inputs shown. An illustration, not evidence.

### C4. A TradingView user
(link removed: private person) : a BTC 15-minute strategy with a 70% win rate and $250,627 backtest profit passed 0 of 1,000 evaluations (5% daily, 10% total, 10% target, 30 days). Method not explained, year not shown. Low trust; good reminder that profit and win rate do not equal a pass.

### C5. Our own earlier result (PRD section 11)
At equal +0.20R and $400 risk on FundedNext 50K: 30% wins at +3R reached a first payout about 22% of the time, 80% wins at +0.5R about 94%. Agrees with everything below.

## D. My arithmetic (MODEL; exact probabilities, not random runs; script `../funded/bin/exact.py`, `ex2.py`)
Assumes independent trades, one a day, fixed risk, win = full R multiple, loss = exactly 1R, edge already after costs. Daily limit never binds at these sizes. Real trades cluster and gap, so treat as a best case.

**FTMO 2-Step, both phases passed (5% Verification; the 6% version is 0 to 3 points lower). Trades in brackets are the average used.**
| Edge after costs | Shape | 0.25% risk | 0.5% | 1% | 2% |
|---|---|---|---|---|---|
| 0 | 2R | 33% | 33% (255) | 32% (65) | 29% (18) |
| +0.05R | 2R | 80% | 59% (253) | 45% (66) | 35% (18) |
| +0.10R | 1R | 100% | 97% (287) | 80% (109) | 58% (33) |
| +0.10R | 2R | 96% (578) | 79% (220) | 58% (64) | 42% (18) |
| +0.10R | 5R | 72% (381) | 52% (107) | 40% (29) | 29% (8) |
| +0.10R | 10R | 52% (216) | 39% (59) | 29% (17) | 17% (6) |
| +0.20R | 2R | 100% (303) | 96% (146) | 79% (56) | 55% (18) |
| +0.20R | 5R | 92% (279) | 70% (98) | 50% (28) | 35% (8) |

Our measured -0.086R average at 2R: 5% at 0.5% risk, 14% at 1%.

**Same edge, static floor against trailing floor (50K futures: +$3,000 target, $2,000 end-of-day trail that locks at the start; best-day rule ignored)**
| Edge, shape | $100 risk | $200 | $500 |
|---|---|---|---|
| 0, 2R | trail 25%, static 40% | 26%, 39% | 28%, 39% |
| +0.10R, 1R | 92%, 98% | 69%, 87% | 45%, 64% |
| +0.10R, 2R | 68%, 87% | 48%, 68% | 37%, 51% |
| +0.10R, 5R | 43%, 63% | 35%, 50% | 31%, 39% |
| +0.20R, 2R | 92%, 98% | 69%, 86% | 47%, 63% |

$200 here is 10% of the loss room, the same as 1% risk on FTMO's 10% room.

**Phase 1 passed within a given number of trades (2R shape)**
| Edge, risk | 20 trades | 60 | 160 | 250 | ever |
|---|---|---|---|---|---|
| +0.10R, 0.5% | 1% | 17% | 57% | 73% | 88% |
| +0.10R, 1% | 20% | 54% | 71% | 72% | 72% |
| +0.20R, 0.5% | 1% | 33% | 84% | 95% | 98% |
| +0.20R, 1% | 29% | 72% | 87% | 87% | 87% |

Losing runs at 36.7% wins over 100 trades: at least 6 in a row 94%, at least 10 in a row 31%. At 1% risk, ten in a row from the start is the whole account.

**Which shape fits which rules**
- **FTMO 2-Step (static, no best-day rule, no time limit):** the kindest set for a 2R or trend-style book. Use 0.5% at 2R, about 0.25% at 5R or more. Open profit on multi-day winners is cushion, not a raised floor.
- **FTMO 1-Step / Instant:** trailing plus best-day rule. Use for frequent, even gains only.
- **Futures firms:** trailing floor, flat each day, caps on payouts, best-day limits of 40% to 55%. Suits 1R to 2R with several small trades a day. At a 40% rule a $3,000 target allows at most $1,200 from the best day, so a 5R win at $250 risk ($1,250) does not fail the account but raises the profit needed to pass, which means more days exposed to the trailing floor.
- **Independence is the hidden condition.** Eight ideas that all lose on the same stock-index day are one bet. With a possible 3% daily limit, six open 0.5% positions hit by one shock end the account.

## E. Regulation and cases
- **CFTC v. Traders Global Group (My Forex Funds)**, complaint filed August 2023: https://cftc.gov/media/9196/enftradersglobalgroupcomplaint082923/download . ALLEGED: 135,000+ customers paid at least $310M in fees; about $137M paid out (about 44% of fees, my division); 24,000 customers had "live" accounts and fewer than 100 of them had even one trade sent to an outside dealer; the firm added spread for winners. These are allegations.
- **Outcome:** dismissed with prejudice, order signed 2025-05-13, with sanctions against the CFTC for its own conduct: https://www.financemagnates.com/forex/my-forex-funds-parent-defeats-cftc-in-court-as-judge-imposes-sanctions/ . The allegations were never tried, so the model was neither cleared nor condemned.
- **Now:** Topstep registered as a swap firm, Tradeify runs a registered introducing broker, MyFundedFutures wants to: https://www.financemagnates.com/forex/us-prop-firms-are-now-moving-inside-the-cftc-perimeter-an-opportunity-or-a-survival-strategy/ . ESMA is "not currently engaged in any substantive discussions" on retail prop trading per CySEC's chairman, and up to 100 firms closed between early 2024 and late 2025 (estimate): https://www.financemagnates.com/forex/prop-trading-slips-down-paris-agenda-as-the-us-steps-up/
- The two CFTC proposals of August and December 2026 (Federal Register 2026-17079, 2026-24896) contain no text on prop firms or simulated funded accounts (word search of both documents).
- Take: the payer is the risk. Payouts are a firm's promise on a demo account. Withdraw early, keep one firm's unpaid balance small.

## F. What Algua should change or test
1. Before any purchase, read the FTMO checkout for our country. Replay both versions (5%/5% and 3% daily/6%).
2. Add a "funded replay" report to strategies that already pass our gates: after-cost R list, exact rulebook, resampled in blocks of days so losing clusters stay together, output P(pass), trades and months to pass, P(first payout). Never use it as evidence of edge.
3. Set the goal for a funded book: at least +0.10R after costs and at least about 150 independent trades a year across ideas. Below +0.05R it is close to a coin flip.
4. Costs of 0.08R use up most of a +0.10R to +0.15R gross edge. Wider stops or longer holds shrink costs against risk more than any pass trick does.
5. Measure FTMO's real swap charges and spreads per symbol before choosing multi-day CFDs. They are missing from this log.
6. Size: 0.5% for 2R ideas, 0.25% for trend ideas with rare large winners, portfolio open risk below 2% if the 3% limit applies. The 2% figure is my judgement, not a source.
7. Uncapped winners (trailing exits) are fine on FTMO 2-Step and poor on futures-firm plans. Decide the venue before choosing the exit.

## G. Not reached
- SSRN papers (403), seen only as search summaries, so no numbers cited: B. C. Lim, "The Price of a Funded Account" (abstract 7178078) and "Phantom Generosity" (7184138); Z. Youngblood, "The Inherent Value of Retail Prop Firms for Fixed-Size Trading Strategies" (7514219). Worth opening by hand.
- Refused (403): Apex help centre, Earn2Trade, E8 Markets, Fortunly by direct download, Invezz rulebook review, CFTC press release 8771-23 (the complaint itself was read).
- Paywalled: Delphic Alpha, "Prop Firm Math".
- Not found: FTMO pass rate, FTMO swap rates, the "selected countries" list.
