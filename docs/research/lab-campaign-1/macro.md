# Lab campaign 1 — `macro`: macro- and volatility-conditioned timing (etf_1d)

Eleven hypotheses, each preregistered and scored once (no rescores, no bug fixes), with the
evaluator from 8dac49e (boundary-bleed fix, global trial count). They were scored at a global
count of 46 trials, and the deflated Sharpe only falls as that count grows. **No survivors.**

| id | mechanism (one line) | source | verdict | train Sharpe | train alpha t | val Sharpe | placebo p | failed checks |
|---|---|---|---|---|---|---|---|---|
| macro_vol_managed | De-lever SPY when lagged 21d realized variance is high: `min(1, (0.15/rv)^2)`, monthly | Moreira & Muir 2017 | rejected | 0.69 | 1.95 | 1.89 | 0.040 | alpha_t, DSR (0.91) |
| macro_credit_lead | Corporate bonds lead equity: SPY if LQD/IEF 63d return > 0, else IEF | Gebhardt et al. 2005; Gilchrist & Zakrajšek 2012 | rejected | 0.59 | 2.21 | 1.40 | 0.069 | placebo, DSR (0.81) |
| macro_growth_trend_claims | Leave SPY only if it is below its 200d average AND jobless claims are up year over year | Philosophical Economics 2016 (Growth-Trend Timing) | rejected | 0.68 | 1.84 | 1.65 | 0.069 | alpha_t, placebo, DSR, validation alpha < 0 |
| macro_curve_term_premium | Hold IEF when T10Y3M is above its 5y median (high term premium) | Campbell & Shiller 1991; Fama & Bliss 1987 | rejected | 0.30 | 2.34 | 0.00 (inactive) | 0.396 | placebo, DSR, validation (curve inverted, never long) |
| macro_real_yield_gold | Hold GLD while the 10y real yield (DFII10) has fallen over 21d | Erb & Harvey 2013 (lagged use original) | rejected | 0.24 | 1.31 | 0.66 | 0.376 | alpha_t, placebo, DSR |
| macro_dollar_trend_em | Hold EEM+DBC while the broad dollar (DTWEXBGS) has fallen over 63d | Avdjiev, Du, Koch & Shin 2019 | rejected | 0.37 | 1.16 | 0.63 | 0.099 | alpha_t, placebo, DSR, validation alpha < 0 |
| macro_vix_term_structure | Hold SPY in VIX/VIX3M contango (5d mean < 1), cash in backwardation | Simon & Campasano 2014 | rejected | 0.45 | 0.75 | 1.53 | 0.406 | alpha_t, placebo, DSR, validation alpha < 0 |
| macro_ml_gbm | Depth-2 boosted trees refit monthly on past months; equal-weight SPY/TLT/GLD with a positive forecast | Gu, Kelly & Xiu 2020 | rejected | 0.36 | 0.28 | 1.37 | 1.000 | alpha_t, placebo, DSR |
| macro_ml_ridge | Shrunk ridge, same 9 lagged macro features, same refit and weighting | Campbell & Thompson 2008; Gu, Kelly & Xiu 2020 | rejected | 0.26 | −0.27 | 1.38 | 1.000 | alpha_t, placebo, DSR |
| macro_vrp_btz | SPY weight = 3y percentile rank of VIX² − 21d realized variance | Bollerslev, Tauchen & Zhou 2009 | rejected | 0.42 | −0.32 | 1.55 | 0.564 | alpha_t, placebo, DSR |
| macro_oil_diffusion | Hold SPY only when WTI has not risen over 21d | Driesprong, Jacobsen & Maat 2008 | rejected | 0.33 | −1.04 | 1.70 | 0.515 | alpha_t, placebo, DSR |

Validation Sharpe is high almost everywhere because 2023–24 was a strong equity market; the
validation alpha shows the equity-timing rules added nothing there. All rules are slow. Turnover
is 1–22× a year and Sharpe at 2× costs stays within 0.06 of the base in every row, so costs
did not decide any verdict.

**Data handling:** `^VIX`/`^VIX3M` close at 16:15 ET, after the 16:00 ETF close, so the
index-based file uses them one bar late. FRED `VIXCLS` is already lagged. The FRED ICE credit
spreads (`BAMLH0A0HYM2`, `BAMLC0A0CM`) start only in 2023-12 in this lake (FRED now serves
three years). That leaves nothing in train, so LQD/IEF stands in as the credit proxy. NFCI was
not tested because FRED serves only the latest vintage and NFCI is re-estimated weekly, so a
backtest on it would use revisions that were not known at the time. ICSA, UNRATE and CPI carry
smaller versions of the same latest-vintage bias.

**Placebo p = 1.0 on both ML files:** checked in a scratch diagnostic outside the ledger, and it
is not a lab artifact. Rolling only within the active window gives the same result, and per
asset the ridge is long 86–97% of the time while the months it sat out were better than
average (per-asset p 0.95–1.0). The models learned "mostly long" and timed the rest badly.

## Lessons

- **Most macro "timing" alpha is a static asset or risk choice.** Curve-term-premium has the
  best alpha t (2.34), but placebo p is 0.40: the alpha is the 2000–2020 bond bull market and
  IEF's negative beta, not the timing. Credit-lead (t 2.21, p 0.07) shows the same pattern more
  weakly, through IEF in 2008/2020. Pure-beta and asset-choice alpha are exactly what the placebo
  check exists to remove. Any future bond/equity rotation should be judged against a
  constant-mix baseline of the same assets.
- **Volatility as a risk signal is the only consistent thread.** Vol-managed SPY (placebo
  0.04, alpha t 1.95, validation alpha positive, smooth neighbours 0.66–0.72) and to a lesser
  degree credit-lead and growth-trend all earn their keep by cutting exposure in high-volatility
  crash regimes. With gross capped at 1 the lab can test only the de-levering half of Moreira &
  Muir, which is probably why it stops just short. This is a *risk-management overlay*, not a
  stand-alone alpha source. Its best use is sizing other strategies, not one more equity-timing
  rule.
- **The famous return predictors did not survive as tradable rules.** VRP (BTZ), oil diffusion
  and the VIX term structure all have negative or near-zero alpha t: in this sample they behave
  like noisy beta. That matches the out-of-sample decay reported by Goyal & Welch-style studies
  and suggests the published effects are smaller than daily ETF costs plus timing noise.
- **Generic ML on a few slow macro features adds nothing.** With ~250 monthly samples, both
  ridge and GBM converge to "long nearly always" and their off-months are worse than random.
  Further ML work here needs more cross-sectional breadth (many assets/countries pooled), not a
  more flexible model on three assets.
- **Most informative follow-ups (not parameter variants):** (1) a vol-targeting *overlay*
  applied to an already-validated return stream, which the lab cannot score today because it
  caps gross at 1; (2) cross-sectional macro sensitivity, e.g. ranking the 25 country ETFs by
  their exposure to dollar or real-yield shocks, which has more breadth than single-asset timing;
  (3) vintage-correct macro data (ALFRED) before any claims/NFCI/CPI surprise idea is worth
  testing.
