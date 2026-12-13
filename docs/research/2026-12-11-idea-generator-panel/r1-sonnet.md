Bottom line: 857 ideas / 6 passes / 0 exam is what an LLM guessing rules without data gives. Stop asking it to invent rules; have it instantiate documented, mechanism-backed effects as constrained specs, and kill most before they use a trial. Expect few survivors.

1. Sources (ranked by durable-edge yield)
- Structural calendars and rulebooks (best): CME contract specs and roll calendars, S&P/Russell rebalance schedule, options/VIX expiries, FOMC/ECB/CPI/NFP calendars, Treasury auction calendars, month/quarter-end pension rebalancing, leveraged-ETF rebalance-at-close mechanics. A named actor is forced to trade at a known time. Add a public event-calendar feature set to the bench before the freeze.
- Academic papers only with an intraday/daily mechanism: overnight vs intraday returns (Lou-Polk-Skouras), pre-FOMC drift (Lucca-Moench), intraday momentum first-to-last half-hour (Gao et al.; Baltussen et al. hedging demand), turn-of-month, time-series momentum and carry (Moskowitz-Ooi-Pedersen, Koijen et al.). SSRN, NBER, Fed/BIS notes. Prefer capacity-limited/flow-based effects (McLean-Pontiff ~58% post-publication decay).
- CFTC COT / Traders in Financial Futures, Treasury auction data: free, suits the 10-day track.
- Practitioner blogs/books (Carver, Quantpedia, Alpha Architect, Kaufman, Chan, Sinclair): for implementation, not as sources of effects.
- Mostly noise: YouTube, Reddit, X, forums (extreme selection bias, course sellers). Use only as a "folklore" arm with a small fixed budget and report its pass rate separately; never let it set focus.
- Broker research / conference talks: pointers to a named flow, then trace it to a primary source.

2. Architecture: claim extractor -> mechanism card -> typed spec -> critics -> queue.
- Claim extractor records claimed market, period, frequency, reported Sharpe, costs, decay.
- Mechanism card: who is forced to trade, why, when, direction, who is on the other side, why not arbitraged; plus 2-3 preregistered dose-response predictions (e.g. effect larger on heavier-flow days), tested only on the final candidate so no extra trials.
- Typed spec (DSL) not free Python: signal, time window, market group, direction, at most 3 integer params -> canonical hashing, duplicate detection, cost math, lookahead linting. One escape hatch with small budget.
- Critics on a different model family from the author; output a numeric prior.
- Human seeding: ~10 owner/practitioner hunches a month, logged.

3. Pre-test filters: cost arithmetic (expected move >= 3x round-trip cost; cap trades/year); power check (could train show t >= 2.7 if the claimed Sharpe were real? if not, route to multi-market/longer hold or drop); duplication via canonical hash then embedding similarity (near-duplicate inherits parent's result, no trial); static lookahead/timestamp lint; data feasibility; family-wide trial budget.

4. Learning: version the generator; each version 100 ideas in the same cells and budget. Continuous metrics: screen pass rate, validation sign-concordance, rank correlation between critic prior and train t. Positive-control benchmark: give it papers for effects believed to exist in MES and check it produces a faithful passing implementation; negative control of published effects that failed to replicate. Null generator (random typed specs) as floor. Power is low: only a doubling of pass rate is detectable. Use post-2026-11 forward data as a rolling fresh validation stream. Calibrate the critic prior against outcomes over time.

Challenges: one validation year is noisy; closing a family at mean train t < 0 kills real families half the time under the null (use mean t < -1 with >= 20 ideas, or a posterior); single-idea exam at Sharpe ~0.75 rejects real 0.3-0.5 Sharpe edges, consider a preregistered combination track; add second-month futures prices before the freeze for carry/roll-yield ideas.

5. Ranked: (1) mechanism-first on structural/flow calendars with calendar features [risk: small, HFT-crowded edges; minute bars may be too coarse]; (2) typed-spec DSL + faithful replication + positive controls [risk: narrows novelty]; (3) pre-test filters + calibrated cross-model critic [risk: miscalibrated critic]; (4) carry/term-structure/COT on multi-market 10-day track [risk: data/roll work, modest premia]; (5) fresh-forward-data evaluation of generator versions [risk: slow].
Expect to fail: mass-mining YouTube/Reddit/X with an LLM; evolutionary recombination or RL on train t-stats (adaptive search not covered by the 0.73% calibration). Avoid raising idea volume.
