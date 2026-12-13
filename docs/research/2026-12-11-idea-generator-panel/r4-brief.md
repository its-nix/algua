# Panel round 4: is the idea-generation plan overengineered?

You were on (or are joining) a multi-model panel advising an owner who runs an automated futures-research system for personal trading. Earlier rounds produced a large design for the idea generator. The owner now says: "I feel like this has become overengineered." Give an independent view. Do not just agree with the owner or with the proposal you find most recent: the value of your answer is disagreement where it is warranted.

## Facts (all true; do not assume more)

- Data: E-mini micro S&P (MES) 1-minute bars from 2010-06. Same-minute prices of ZN (10y notes), CL (crude), NG, GC, HG, 6E, 6J are available as rule INPUTS; today a rule can only TRADE MES.
- Periods: train 2010-06 to 2023-11; validation 2023-11 to 2024-11; sealed 2024-11 to 2026-11. Research never reads sealed data; a separate judge does.
- Current generator: an LLM worker reads one source (paper or video) per cycle and writes intraday MES rules as small Python files. Rules must be flat by 15:00 CT and make at least 40 entries. The worker's feedback ("lessons") includes validation results: a leak.
- Screen (frozen, calibrated): best of up to 9 settings per idea, train t >= 2.70 plus robustness checks. Calibration with planted fake ideas: worthless ideas pass 0.73%; screen plus exam 0.15%.
- Exam: sealed P&L positive AND t >= 3 over research plus sealed combined (about 16 years, roughly Sharpe 0.75 a year). An idea must expect at least 30 sealed trades (about 15 a year in train) to be examined.
- Results: 857 ideas scored, 6 screen passes (consistent with luck), exam 0 pass, 3 fail, 3 inconclusive.
- Famous documented effects (pre-FOMC drift, month-end flows, leveraged-ETF rebalancing) were only tested in squeezed intraday-MES form, not as published. Earlier hand tests of multi-day MES trend, overnight drift and short-term reversal were rejected.
- Owner constraints: no money spent without approval (data purchases capped at $200 total); never read sealed data; personal trading first, small account.

## Option A: "simple upgrade" (the latest proposal from the earlier rounds)

Fix the validation leak. Add one new part: a point-in-time event calendar (FOMC, CPI, NFP, EIA oil and gas reports, Treasury auctions, rolls, expiries, month ends). Teach the simulator overnight holds up to 10 days and trading the seven other markets, then re-calibrate the screen once and freeze it. Each idea file opens with a six-line mechanism card (forced trader, clock, market, direction, falsifier, expected trades). The idea check adds three cheap tests: expected move >= 3x costs, >= 15 trades a year, no duplicates. A family with many ideas and no pass is paused. Then the experiment: 100 documented-source ideas vs 100 invented ideas, equal budget, judged once on the validation year. Deferred: typed spec language, COT positioning data, combination of weak strategies, multi-market portfolio scoring.

## Option B: "five faithful tests first" (a challenge to A)

Before building any generator machinery, hand-test about five well-documented effects in their published form on the existing screen and exam, each preregistered. Needs only: a hand-checked file of event dates, multi-day holds for the needed markets, and trading ZN and CL. Rationale: (1) if one passes, the bench is shown able to pass a real effect, and the generator gets a worked example; (2) if all fail, building a generator for that class of effect is pointless, learned cheaply; (3) A's 100-vs-100 comparison likely shows 0 vs 0 passes and so tells nothing. Keep: frozen screen and exam, the leak fix, preregistration. Everything else waits until something passes.

## Answer these (at most 700 words, numbered, bottom line first)

1. Is the plan overengineered? Choose A, B, or your own C, and say why. Then give the strongest argument AGAINST your choice.
2. If you favour testing documented effects: name up to five, each with exact market, entry and exit clock, holding period and direction. For each, count the expected trades in train and in the two sealed years, check it against the 30-sealed-trade rule, and judge whether t >= 3 over 16 years is plausible given what is published (including post-publication decay). Say which effects should be dropped for lack of power.
3. What is the minimum infrastructure for your choice? Name anything in A or B that can be cut further.
4. Decision rule: what outcomes of your first step lead to what next step? Be concrete (for example "0 of 5 pass -> ...").
5. One thing both A and B miss, if any.
