<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/exports/readme-banner-dark.png">
  <img src="docs/brand/exports/readme-banner.png" alt="Algua" width="800">
</picture>

# Algua

Algua researches systematic trading strategies, aiming for ones that stay profitable after costs
in any market and any holding period. It holds a futures research system, a cross-asset research
lab and an attended, paper-only IBKR desk experiment. Nothing here trades real money. See the
[product requirements](docs/PRD.md), the [architecture map](docs/architecture.md) and the
[research record](docs/research/).

## Quick start

With Python 3.12 and uv installed, from the repository root:

```bash
uv sync
uv run algua doctor
uv run algua futures synthetic-smoke    # offline one-slot desk on generated minute bars
uv run algua futures idea-check --help  # test an idea file on invented sessions
```

Real research runs need licensed minute data, which is never stored in this repository.

## The offline futures desk

The smoke command uses generated minute bars, two fixed-priority proposals and a temporary journal.
Its JSON shows which proposal got the slot, when it filled, how the protective orders resolved and
the result after fees. It runs locally without broker credentials or orders.

| To exercise | Add to the smoke command |
| --- | --- |
| An opening gap through the stop | `--scenario gap_stop` |
| An early close | `--session 2025-01-09` |
| A $400 daily-limit breach | `--scenario daily_limit` (expected exit code 1 with a JSON incident) |

Run `uv run algua futures synthetic-loop` to exercise the event service for one fixture session.
It stages three unfilled brackets on an in-memory Gateway. After reopening the temporary journal
with the first bracket working, the desk rejects its replayed minute and a new occupied minute.
Scripted cancellations free the slot for the next two episodes. Account callbacks and a periodic
readback run independently of proposal collection. The default uses the trusted fixture replies.
`--worker-image sha256:…` runs the same fixed strategy through B3 using a pinned local image.

To save a synthetic observation, run `uv run algua futures synthetic-observe --save FILE`.
Recompute its accounting in a fresh process with `uv run algua futures synthetic-replay FILE`.
New captures bind the simulator version, tick value, per-fill fee, slippage and scheduled
overhead to the capture digest. If scoring policy has changed, or a legacy capture omits it,
use `synthetic-replay FILE --diagnostic-rescore` to score with the current policy. The report
labels the rescore and shows both policies when available. Replay’s `--save` copies the
original capture byte for byte.

One scheduled session here means the fixture’s nine-minute window on a healthy account.
Each timely, valid non-flat member signal on an eligible close gets an independent H3 episode,
including signals the desk skips for priority or an occupied slot. Episode amounts are cents
at modeled fill prices after slippage, with 60 cents per filled side. Expired unfilled limits
cost zero. The executable desk takes only selected episodes and deducts the pipeline fixture’s
750 cents once per scheduled session, including a fully observed idle session. An incomplete
worker observation, stale decision batch or unresolved member path leaves the reported session
net unknown. A missing price required by the selected desk path aborts replay.

To sign one trusted timed-exit fixture, put a disposable public key in a fresh scratch
directory's `allowed_signers` file under principal `b2-owner`. Run
`uv run algua futures synthetic-smoke --signed-fixture-dir "$scratch"`. The command holds
the new journal's lock and publishes `$scratch/package.json`. Inspect the package, then run
`ssh-keygen -Y sign -f "$disposable_key" -n algua-futures-b2-offline-v1 "$scratch/package.json"`
in another terminal within 120 seconds. Success reports the SHA-256 of those exact bytes.
The scratch journal retains the receipt and reserved bar. A finished decision records
`inputs_sha256` over the member requests, risk caps and exact reply bytes in priority order,
together with its episode and legs when an entry is selected.
Each new ceremony requires a fresh journal.

## Futures qualification

- **Market data.** The importer can pin dated-contract minute bars and verify them on readback. Qualifying the historical dataset still requires exchange calendar coverage, vendor contract mappings and a verified export. See the [MES history guide](docs/mes-history.md).
- **Research.** The simulator models fills, gaps, fees and skipped trades. The proposed scaling rule exceeded its false-positive target in rare-loss simulations, so statistical acceptance remains open. See the [pipeline study](docs/research/2026-11-26-pipeline-simulation.md).
- **Paper execution.** An attended IBKR adapter exists. Broker-side protection, account recovery and forward performance still need observations on the intended paper installation. See the [broker probe results](docs/acceptance/ibkr-paper-probe-results.md).

