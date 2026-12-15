# The research lab: contract for hypothesis authors

The lab turns one idea into one small file. A single evaluator scores every file. Each file is one
hypothesis: a distinct economic mechanism, not a parameter variation of an existing file.

## Write a hypothesis

Create `algua/lab/hypotheses/<id>.py`:

```python
META = {
    "id": "<id, same as the file name>",
    "family": "trend | momentum | reversal | carry | value | volatility | seasonality | event | "
              "macro | stat_arb | microstructure | flow | ml | other",
    "dataset": "etf_1d | crypto_1d | crypto_1h",
    "mode": "close_to_close",        # optional: or "overnight" / "intraday" (etf_1d only)
    "mechanism": "Why this should earn money and who pays for it (one or two sentences).",
    "source": "Paper, practitioner source or 'original'",
    "params": {"lookback": 20},      # preregistered: chosen BEFORE the first run
}

def weights(panel, lookback):
    """Return target weights: index = bars, columns = symbols. Row t may use data up to t only."""
```

Rules for `weights`:

- **Timing.** Row t is decided at bar t's close and earns the next bar's return. Use only data
  up to and including row t: `shift(+k)`, `rolling` and `expanding`, never `shift(-k)` or
  full-sample statistics. The lab recomputes weights on truncated data and rejects any file
  whose past weights change.
- **Values.** Positive is long, negative is short. The lab caps gross exposure at 1 per bar and
  ignores weights on symbols without a price that bar or below a liquidity floor (20-bar median
  traded value: ETF $5M/day, crypto $20M/day or $1M/hour).
- **Pandas.** Use `pct_change(fill_method=None)`. Leave NaN where a symbol has not started trading.
- **Pure function.** No network, files or randomness. The lab runs with the network switched off.

## Data (`panel`)

| Dataset | Bars | Symbols | Cost per side | Extra frames (`panel.extra[...]`, aligned to the bars) |
|---|---|---|---|---|
| `etf_1d` | US trading days, 1993+ (adjusted OHLCV) | 68 cross-asset ETFs: US indexes, sectors, styles, 25 countries, Treasuries, credit, TIPS, commodities, gold miners, currencies, REITs | 3 bps | `index`: ^VIX ^VIX3M ^VIX9D ^VVIX ^SKEW closes. `fred`: VIXCLS DGS3MO DGS2 DGS10 DGS30 T10Y2Y T10Y3M BAMLH0A0HYM2 BAMLC0A0CM DTWEXBGS DFII10 T5YIE DCOILWTICO ICSA NFCI UMCSENT CPIAUCSL UNRATE, already lagged by publication delay |
| `crypto_1d` | UTC days, 2019-09+ | 28 Binance USDT perpetuals (2020-era large caps, incl. delisted LUNA/MATIC) | 6 bps | `funding` (rate paid per bar; long pays when positive, charged automatically), `taker_buy_quote`, `fred` |
| `crypto_1h` | UTC hours, 2019-09+ | same | 6 bps | same |

Known limitation: a bar with no next price (delisting, data gap) earns no price P&L, and the forced exit still pays costs.

Data caveats: `index` (VIX family) is lagged one bar because those indexes close after the ETFs. FRED's ICE BofA credit spreads only cover the last ~3 years (licensing), so use LQD/HYG vs IEF as the credit proxy in train. FRED values are latest revisions, not point-in-time vintages (material for NFCI, claims, unemployment, CPI).

Prices: `panel.open/high/low/close/volume` (crypto volume is quote volume in USDT). The benchmark
is SPY for ETFs and BTCUSDT for crypto.

## How a hypothesis is judged

Scoring uses train (start → 2022-12-01) and validation (→ 2024-12-01). Data from 2024-12-01 is
sealed and never loaded for research. A **survivor** must pass every check:

- It is causal and active.
- Train net Sharpe is positive at twice the costs.
- Train alpha over the benchmark has a Newey–West t of at least 2.
- It beats circular time-shifts of its own weights (placebo p ≤ 0.05). Pure beta fails this.
- Plateau: at least 80% of the ±20% parameter neighbours are positive, with a median of at least
  half the base.
- Deflated Sharpe ≥ 0.95, using the global trial count.
- Validation Sharpe and alpha are both positive.

A survivor then gets an independent review and only then, once, the sealed screen
(`algua lab judge`, which only the orchestrator runs).

## Commands

Run them from the worktree root:

```bash
docker run --rm --network none -v "$PWD":/w -v algua-linux-venv:/venv \
  -v $HOME/algua-data/lab:/lab -w /w -e ALGUA_LAB_DIR=/lab \
  -e UV_PROJECT_ENVIRONMENT=/venv -e UV_LINK_MODE=copy -e UV_OFFLINE=1 \
  ghcr.io/astral-sh/uv:python3.12-bookworm \
  sh -c 'uv run --frozen --offline algua lab run --only <id> --workers 2'
```

`algua lab report` prints the leaderboard. Its `trial_basis` shows the single trial count the bar
used (`algua/trials`) and whether it read a live futures idea ledger. On the VPS, where that ledger
lives, add `-v /home/algua/algua-data/futures-ideas:/ideas:ro -e ALGUA_FUTURES_IDEA_DIR=/ideas`
so a ledger ahead of the repository file raises the bar at once; without it the file's snapshot
counts.

## Honesty rules

- **One file is one mechanism.** Parameter sweeps are not new hypotheses; the neighbours already
  cover ±20%.
- **Preregister.** Choose the params from the source or from first principles before the first
  run.
- **Every rescore counts.** Any edit makes a new variant, and the ledger counts every variant and
  every neighbour toward the multiple-testing bar.
  - Fix genuine bugs only, at most once.
  - Never tune on validation results.
  - A rejected idea stays rejected. Record what it taught instead.
- **Never write data rows into the repository.** The data lives in `~/algua-data/lab`.
