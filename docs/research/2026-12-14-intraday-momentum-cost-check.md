# Intraday momentum (Baltussen et al. 2021): real before costs, negative after, in all 8 markets

Date: 2026-12-14. Train years only (2010-06-06 to 2023-11-26). Validation and sealed years were not
read, so nothing is burned. This is a diagnostic, not a preregistered screen: the paper's own numbers
said costs would decide it, so the cost arithmetic was checked first.

## Source and rule

Baltussen, Da, Lammers and Martens, "Hedging demand and market intraday momentum", JFE 142 (2021).
Signal: r_ROD = price 30 minutes before the close / previous day's close - 1 (Eq. 2). Trade: long the
last 30 minutes if r_ROD > 0, short otherwise (Eq. 12), every day. Closes from Table 1 (ET): NQ
16:00, ZN 15:00 (end of settlement), 6E and 6J 15:00, CL and NG 14:30, GC 13:30, HG 13:00.

Paper, Table 6, 1/N portfolios 1974-2020, gross of costs: annual return 6.86% equity, 2.16% bonds,
4.34% commodities, 0.85% currencies, about 2.7, 0.9, 1.7 and 0.3 bp per day. The paper says "we do not
consider transaction costs" and claims a positive net Sharpe only for S&P futures at a cost of one
tick.

## Method

Owned Databento 1-minute bars, front contract = most volume in the 6.5 hours before the close; prices
are the last trade in the 10 minutes before each time point; the previous close is the same
contract's. Costs per round trip: one tick of slippage per side plus commission per side ($0.60 for
the micro Nasdaq, $1.50 for the full-size contracts, as in the 2026-12-13 ZN test), divided by the
entry price. S&P was not rerun here: the earlier MES "late momentum" variant already failed.

## Result (train, about 3,200-3,400 trades per market)

| Market | Gross bp/trade | Gross t | Cost bp | Net bp | Net t |
|---|---|---|---|---|---|
| NQ | 1.59 | 2.77 | 2.37 | -0.78 | -1.36 |
| ZN | 0.49 | 4.46 | 2.72 | -2.23 | -20.3 |
| 6E | 0.10 | 0.63 | 1.05 | -0.95 | -5.95 |
| 6J | -0.13 | -0.83 | 1.33 | -1.46 | -9.27 |
| CL | 2.27 | 1.77 | 3.62 | -1.35 | -1.05 |
| NG | 4.89 | 3.79 | 7.50 | -2.61 | -2.02 |
| GC | 0.59 | 2.30 | 1.59 | -1.00 | -3.88 |
| HG | -0.28 | -0.83 | 3.60 | -3.89 | -11.4 |

Equal-risk portfolio of the 8 markets: gross t 4.7, net t -17.5.

## Conclusion

The effect reproduces before costs (portfolio gross t 4.7; ZN, NG, NQ and GC individually), so the
data and timing are right. In no market does the gross edge reach the cost of one round trip: the best
ratios are NQ, NG and CL at about two thirds. A trader paying the spread cannot capture it; only near
zero slippage (passive fills, which are mostly adverse) would leave NQ positive. Do not re-run this
effect with market orders on these markets. Together with the 2026-12-13 ORB result, the strongest
published intraday effects on liquid futures are smaller than one round trip of taker cost.
