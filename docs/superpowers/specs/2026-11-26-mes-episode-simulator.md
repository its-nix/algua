# H3 frozen MES episode model, 2026-11-26

Version `mes-minute-fixture-v2` models one standalone limit-entry proposal for one MES. All timing, fill and cost assumptions below are synthetic research fixtures. Empirical calibration and qualification require independent observations. Change the version and row identity for any change in economics, ordering or eligibility.

## Inputs and identity

The caller supplies a frozen row ID, a worker Proposal carrying its stable signal ID, the decision MinuteBar and subsequent H1 minutes. The pair (row ID, signal ID) identifies the opportunity across feeds and retries. Retain model version, dated contract, session date, side, proposed ticks, decision close, eligibility, outcome, entry/exit minute and price, terminal time, gross dollars, fees and net dollars. Fill timestamps label the minute, with no inferred intraminute clock. Row provenance, deduplication, desk allocation, account limits and overhead belong to callers.

Use the session-selected outright throughout. Prices are positive integer ticks with the worker's bracket ordering and wire range. Require traded decision data. Reject duplicates, disorder, missing minutes or a switch of contract/session in the path needed to resolve the episode. Truncated paths raise an error unless the clock already proves expiry. Missing data cannot certify a flat position. A zero-volume supplied minute has no executable price.

## Ordering and costs

1. The decision uses only the closed minute. Submit at its end, eligible at the next minute's open (one-bar lag, zero additional whole-minute delay). H1 allows submission strictly before cutoff. Late decisions and flat proposals return zero-dollar outcomes. A resting entry can fill until H1 expiry, exclusive.
2. For a buy require low strictly below limit, for a sell require high strictly above. Fill exactly at the limit, including opening improvements forgone. Protection activates on entry. A stop touch suffices. A target limit requires strict trade-through and fills at the target price. Before timed exit, if a position entered in an earlier minute and the open trades through its target, the target fills before any later stop touch. When the minute range permits both exits and their order is unknown, the stop wins. In an intraminute entry bar, credit a target only when entry was already through at the open or the close proves a subsequent target trade-through. A same-bar adverse stop is always reachable after the limit crossing.
3. Stop fills one adverse tick beyond the worse of the stop and the opening price. A price gap has no artificial cap. From H1 timed exit onward force flat on the first traded open before flat check, one adverse tick from open. At that open an already breached stop takes precedence. Failure to establish flat by the deadline invalidates the observation.
4. Each fill costs USD 0.60 in fees. Slippage is embedded in execution prices. One MES tick is USD 1.25. Net is signed exit-minus-entry ticks times tick value less both fees. Zero fills cost zero. There are no random draws or external effects.

## Frozen fixture cases

Replay long and short touches, expiry, ambiguous brackets, an opening stop gap, an opening target trade-through followed by a stop touch, same-minute entry ordering, early-close timed flatten, zero volume, incomplete paths, invalid prices/contracts and identical repeated input. Exercise the submission and expiry boundaries and distinguish unobserved outcomes from economic zeroes.
