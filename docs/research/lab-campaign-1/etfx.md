# Lab campaign 1 — `etfx`: cross-asset risk premia and cross-sectional anomalies (etf_1d)

Twelve hypotheses, each scored once (no reruns, no bug-fix rescores). They were scored with the
evaluator from commit 8dac49e, which fixed the train/validation boundary bleed; the stored results
carry its `dsr_inputs`. The ledger had 119 trials when they were scored. Before scoring, every file had its weights checked for shape, activity, exposure
and causality, without looking at returns. All twelve were causal. Three planned files (VRP timing,
curve-slope term premium, country-ETF weekly reversal) were deleted unrun because `macro_vrp_btz`,
`macro_curve_term_premium` and `rv_country_reversal` already cover them.

| id | mechanism (one line) | source | verdict | train Sharpe | train α t | val Sharpe | placebo p | failed checks |
|---|---|---|---|---|---|---|---|---|
| etfx_xsmom_12_1 | 12-1 momentum, risk-adjusted, $-neutral within 7 asset classes | Asness-Moskowitz-Pedersen 2013 | rejected | 0.24 | 1.82 | -0.26 | 0.069 | alpha_t, placebo, DSR, validation |
| etfx_credit_spillover | last month's SPY sign sets the hedged credit position (HYG/LQD/EMB vs IEI/IEF) | Gebhardt-Hvidkjaer-Swaminathan 2005; Downing-Underwood-Xing 2009 | rejected | 0.17 | 1.49 | 0.05 | **0.030** | 2x cost, alpha_t, DSR, validation |
| etfx_max_lottery | short last month's highest MAX(5) equity ETFs, long the lowest | Bali-Cakici-Whitelaw 2011 | rejected | 0.01 | 1.89 | -0.44 | 0.376 | 2x cost, alpha_t, placebo, plateau, DSR, validation |
| etfx_bab | beta-neutral long levered low-beta, short high-beta equity ETFs | Frazzini-Pedersen 2014 | rejected | 0.09 | 1.30 | -0.65 | 0.475 | alpha_t, placebo, DSR, validation |
| etfx_52wk_high | long ETFs nearest their 52-week high, short furthest | George-Hwang 2004 | rejected | -0.11 | 0.73 | -0.39 | 0.614 | 2x cost, alpha_t, placebo, plateau, DSR, validation |
| etfx_fip | momentum only in winners/losers with continuous (low-ID) paths | Da-Gurun-Warachka 2014 | rejected | 0.05 | 0.63 | -0.60 | 0.139 | alpha_t, placebo, plateau, DSR, validation |
| etfx_resid_mom | SPY-beta-hedged 12-1 residual return / residual vol | Blitz-Huij-Martens 2011 | rejected | 0.00 | 0.42 | -1.36 | 0.307 | 2x cost, alpha_t, placebo, plateau, DSR, validation |
| etfx_downside_beta | long high relative downside beta (β⁻−β), short low | Ang-Chen-Xing 2006; Lettau-Maggiori-Weber 2014 | rejected | -0.08 | -0.20 | 0.27 | 0.465 | 2x cost, alpha_t, placebo, DSR |
| etfx_oil_roll_carry | sign of trailing USO-minus-WTI-spot roll yield: long backwardation, short contango | Gorton-Hayashi-Rouwenhorst 2013; Koijen et al. 2018 | rejected | -0.18 | -0.66 | 0.01 | 0.881 | 2x cost, alpha_t, placebo, plateau, DSR, validation |
| etfx_ltrev_5y | value proxy: buy 5y (t-60..t-13m) losers within class, sell winners | AMP 2013; Balvers-Wu-Gilliland 2000 | rejected | -0.21 | -1.29 | -0.81 | 0.921 | 2x cost, alpha_t, placebo, plateau, DSR, validation |
| etfx_corr_risk | SPY exposure (0–1) = trailing rank of avg sector correlation | Pollet-Wilson 2010 | rejected | 0.35 | -1.31 | 1.42 | 0.871 | alpha_t, placebo, DSR |
| etfx_seasonal_month | long assets whose same-calendar-month return was high in the past 5 years, within class | Keloharju-Linnainmaa-Nyberg 2016 | rejected | -0.35 | -2.17 | 0.37 | 0.881 | 2x cost, alpha_t, placebo, plateau, DSR |

No survivors. Nothing looked too good, so no look-ahead hunt was needed; the per-file causality
check passed for every file.

## Lessons

- **Price-only cross-sectional premia among diversified ETFs are close to zero after costs.** All
  four momentum flavours (12-1, 52-week high, residual, frog-in-the-pan) were weak. The best,
  `xsmom_12_1`, made all of its train profit in 1997–98 (+20%, +15%). That was the Asian crisis,
  when only country ETFs were ranked and their early prices were often stale: EWC and EWS each
  have more than 400 zero-return days. Its 2000–2022 return is about flat. These four are not
  independent evidence. They are one dead premium, tested four ways.
- **Low-risk anomalies (BAB, MAX, downside beta) barely exist in ETFs.** The SPY-relative alpha of
  BAB and MAX is mostly their negative beta. Their own Sharpes are about zero. Diversified
  baskets have little idiosyncratic lottery demand, and the leverage-constraint demand that drives
  BAB is concentrated in single stocks.
- **Price-based value (5-year reversal) lost money because 2001–2022 rewarded persistent winners**
  (US over international, growth over value). A real value test needs fundamental value (country
  CAPE or earnings yield, bond real yield, FX PPP). The panel has none of these.
- **Carry cannot be measured from this panel.** Realised roll yield lags the futures curve, so
  `oil_roll_carry` stayed long into the 2008, 2014 and 2020 crashes. I checked that the short side
  was correct: the strategy was short throughout 2015–17. The most informative follow-up in this
  area is **data, not more ideas**: commodity front/second-month futures curves, foreign short
  rates or FX forward points for currency carry, and a full Treasury curve. Carry is the canonical
  cross-asset premium we have not yet tested.
- **The equity→credit lead-lag is the one timing signal that beat its placebo (p 0.03).** It
  failed on costs (32× turnover a year; negative Sharpe at 2× costs) and on concentration: its
  profit came from 2008–09. It is worth noting as a crisis-regime effect, not as a trading
  candidate. A lower-turnover version would only be a parameter variant.
- **Slow macro and risk proxies that scale a long-only SPY position (`corr_risk`) lose alpha
  against SPY.** They cut exposure when expected returns are actually high (after stress). The
  lab's alpha and placebo checks correctly treat them as beta with worse timing.

## Data caveats for the lab (not code changes)

- `panel.extra["index"]` aligns ^VIX and other index closes to the same bar. VIX settles at
  16:15 ET, 15 minutes after the ETF close, so using a same-bar value is a small look-ahead. I
  lagged it one bar. Other authors should do the same.
- FRED now serves only about 3 years of the ICE BofA spread series (BAMLH0A0HYM2 and
  BAMLC0A0CM start on 2023-12-06 in the lake), so they cannot be used for training.
- Country ETFs from 1996 to 2000 contain many stale (zero-return) prices. Results that depend on
  those years should be discounted.
