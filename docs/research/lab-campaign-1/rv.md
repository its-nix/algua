# Lab campaign 1 — relative value, stat-arb and short-horizon reversal (`rv`)

Dataset `etf_1d`, `close_to_close`, all params preregistered and scored once (no rescoring, no
bug fixes after the first score). Cross-sectional files apply a fixed $5M 63-day median dollar-
volume filter: the 1996–2000 country and sector ETFs traded under $1M/day with 10–20% zero-return
days, so unfiltered reversal results there would mostly be bid–ask bounce on stale prints.
`rv_country_reversal` was written and then deleted unscored, because `etfx_country_strev` already
tests the same mechanism. Global trial count at scoring: about 155.

| id | mechanism (one line) | source | verdict | train SR | train α t | val SR | placebo p | failed checks |
|---|---|---|---|---|---|---|---|---|
| rv_month_end_rebalance | Front-run month-end pension stock/bond rebalancing (short the MTD winner, risk-balanced SPY vs TLT) | Harvey, Mazzoleni & Melone 2025 | rejected (near miss) | 0.48 | 2.46 | 1.80 | 0.010 | deflated_sharpe (0.49) |
| rv_rsi2_index | Buy RSI(2)<10 in index ETFs above their 200d SMA, exit above the 5d SMA | Connors & Alvarez 2009 | rejected (near miss) | 0.54 | 2.07 | 1.07 | 0.010 | deflated_sharpe (0.62) |
| rv_pairs_coint | Rolling-regression z-score reversion of 6 linked ETF pairs (EWA/EWC, EWH/EWS, …) | Gatev et al. 2006; Chan 2013 | rejected | 0.43 | 1.83 | −0.10 | 0.010 | alpha_t, DSR, validation |
| rv_stock_bond_shock | Fade extreme 3-day risk-balanced SPY-vs-TLT moves (>2σ), hold 5 days | original (Nagel 2012; flight to quality) | rejected | 0.18 | −0.03 | 0.44 | 0.109 | alpha_t, placebo, DSR |
| rv_ml_ridge_xs | Ridge on ranked 1/5/21/63/252d returns, refit monthly on an expanding window, 5d target | Gu, Kelly & Xiu 2020 | rejected | 0.05 | 0.76 | −0.71 | 0.109 | 2x cost, alpha_t, placebo, DSR, validation |
| rv_dispersion_reversal | Fade 5d SPY moves only when cross-sector dispersion is low (broad, non-informational move) | original | rejected | −0.05 | −0.37 | −0.42 | 0.059 | all but causal/active |
| rv_sector_reversal | Weekly sector-neutral reversal across SPDR sectors | Lehmann 1990; Nagel 2012 | rejected | −0.16 | −1.34 | −0.64 | 0.327 | all but causal/active |
| rv_producer_lag | Producers (GDX, XLE) catch up to their commodity's 5d move, beta-hedged | Hong, Torous & Valkanov 2007 | rejected | −0.44 | −2.09 | −0.11 | 0.871 | all but causal/active |
| rv_pca_residual | Avellaneda–Lee OU s-score on 5-PCA-factor residuals, factor-hedged | Avellaneda & Lee 2010 | rejected | −0.59 | −3.74 | −0.50 | 0.010 | 2x cost, alpha_t, plateau, DSR, validation |
| rv_leadlag_size | Small-cap ETF catches up to its large-cap pair's daily outperformance (SPY→IWM etc.) | Lo & MacKinlay 1990 | rejected | −0.90 | −5.01 | −1.76 | 0.010 | 2x cost, alpha_t, plateau, DSR, validation |
| rv_treasury_fly | IEF vs SHY/TLT butterfly residual z-score reversion | Duarte, Longstaff & Yu 2007 | rejected | −1.81 | −8.96 | −2.10 | 0.040 | 2x cost, alpha_t, plateau, DSR, validation |

Approximate gross (pre-cost) train Sharpe, from the net return plus turnover times 3 bps:
pairs 0.75, lead-lag 0.61, month-end 0.61, RSI2 0.62, PCA residual 0.51, Treasury fly 0.34,
sector reversal 0.15, producer lag −0.19.

## Lessons

- **Short-horizon reversal is real gross but dies at 3 bps per side.** PCA residual,
  size lead–lag and the Treasury fly all beat their placebo (p ≤ 0.04), so the timing carries
  information. Their gross Sharpe of 0.3–0.6 still turned into net Sharpe of −0.6 to −1.8 at
  turnover of 70–170 per year, or because the spread's volatility is tiny (fly: 0.3%/yr).
  More signal variants will not fix this. Only a cost-side change could: trading less
  (higher entry bands, longer holds), or executing at the close or a midpoint. Test that as one
  cost-aware design, not as a sweep.
- **Flows with a calendar or forced-trade trigger did best.** Month-end rebalancing and
  RSI(2) dip-buying passed every check except deflated Sharpe at about 155 trials. Both are
  low-turnover and paid by price-insensitive traders. Month-end was not a disguised long-bond
  month-end effect: its average net weight was close to zero, and its validation results were
  strong (Sharpe 1.8, α t 2.5). Those validation years cover only 2023–24, though. Both stay
  rejected. The useful next test of the rebalancing mechanism is a different implication it
  predicts, such as the pressure reversing early in the following month, not a retune.
- **ETF cross-sections are too few, too correlated and too efficient for classic
  stat-arb.** Sector reversal had a gross Sharpe of about 0.15. The industry literature
  documents short-horizon momentum, not reversal, so this was a weak prior. Pairs had a
  positive train result but negative validation. Pairs on 6 hand-picked spreads amount to about
  6 bets.
- **No producer under-reaction at the daily/weekly horizon.** Miners and energy stocks do
  not lag GLD/USO; the sign was slightly negative. The commodity-leads-equity effect in the
  literature is monthly and macro, and other campaign areas cover that better.
- **The ML ranker learned nothing durable.** A linear model on lagged returns sits close
  to zero because reversal and momentum net out across this universe. More model capacity
  on the same price-only features is unlikely to help. ML is worth retrying only with
  features that carry new information (flows, premiums/discounts, volume, macro).
- **A lab limitation, not a bug.** Weights decided at close t cannot see the open of t+1,
  so "intraday reversal after a large overnight gap" cannot be expressed in `intraday` mode.
  It would need an open-decided mode.
