# Lab loop: the persistent research cycle

One cycle runs per day. An orchestrator agent (scheduled task) owns the cycle; up to five child
agents do the research. Each cycle must leave the system a better researcher than it found it.

## Cycle

1. **Orient.**
   - Read `algua lab report`, the latest `docs/research/lab-campaign-*/` lessons, and the open items
     in this file.
   - Weekly (Mondays), run `algua lab refresh` to append new market data.
2. **Choose the campaign by information value, not habit.**
   - Rank candidate areas by how much a result would change our beliefs per unit of cost.
     Under-explored families or datasets come first, then follow-ups that earlier lessons named,
     then data that would unlock new mechanisms. Repeats of rejected mechanisms are excluded.
   - Pick three to five areas, spread across at least two model providers (Claude and Codex).
3. **Extend the harness only when it is the bottleneck.** Examples: a new free dataset that unlocks
   many hypotheses, a missing execution mode, or a lab bug. Make the change in the orchestrator with
   tests; never in child agents.
4. **Fan out.**
   - Use one child per area, with the common brief (see `lab-campaign-1/README.md`) and about 10
     distinct hypotheses each.
   - Children write only hypothesis files and their campaign note, and never commit or judge.
5. **Validate survivors ruthlessly.**
   - A different provider reviews each survivor's code for look-ahead, data errors and leakage. It
     then independently reimplements the signal and must reproduce its train numbers.
   - Only a verified, unchanged survivor gets `algua lab judge`, which can run once per hypothesis.
6. **Record and learn.**
   - Commit the hypothesis files, campaign notes and harness changes to the research branch, and
     push it.
   - Update the scoreboard below. Synthesise cross-campaign lessons into the next cycle's
     priorities.
7. **Promote.**
   - A sealed-screen pass becomes a paper candidate. Paper observation is autonomous. If no execution
     path exists for that market, building one becomes the top engineering priority.
   - Real money always needs the owner's signed approval.

## Budget and limits

- At most one cycle per day and at most five child agents per cycle.
- Data must be free unless the purchase fits the approved data cap and is recorded.
- Escalate to the owner only for spending beyond approved limits, credentials, material financial
  exposure, irreversible external actions or real money.

## Scoreboard (update every cycle)

| Date | Cycle | Distinct hypotheses (cumulative) | Trials (cumulative) | Families × datasets covered | Survivors | Sealed passes | Paper candidates |
|---|---|---|---|---|---|---|---|
| 2026-12-06 | 1 | see `algua lab report` after campaign 1 | | | | | |

## Open directions (maintained by the orchestrator)

- **Intraday futures through the lab.** Add an MES/gold minute dataset adapter so the earlier
  bespoke tests are reproducible and new intraday ideas cost one file each.
- **More free data.**
  - Kenneth French factors, for factor-neutral alpha.
  - CFTC Commitments of Traders, for positioning.
  - Treasury auction calendars, for event effects.
  - Crypto open interest and long/short ratios from the Binance data archive.
- **Survivorship-safe equities.** A point-in-time single-stock universe (the VPS mid-cap dataset)
  for cross-sectional anomalies.
- **Signal-duplicate screen.** Store each hypothesis's train return series and flag correlation
  above 0.8 with an earlier hypothesis.
