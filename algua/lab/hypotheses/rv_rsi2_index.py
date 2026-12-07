"""Connors RSI(2) oversold bounce in US index ETFs, only inside a long-term uptrend."""

import numpy as np
import pandas as pd

META = {
    "id": "rv_rsi2_index",
    "family": "reversal",
    "dataset": "etf_1d",
    "mode": "close_to_close",
    "mechanism": "Sharp multi-day selloffs inside a bull market are often driven by "
    "de-risking and margin flows rather than news; buying the oversold index supplies "
    "liquidity and earns the snap-back. Index ETFs are liquid, so the edge is testable net "
    "of costs.",
    "source": "Connors & Alvarez 2009, Short Term Trading Strategies That Work (RSI(2))",
    "params": {"entry": 10.0, "trend": 200, "exit_ma": 5},
}

INDEXES = ["SPY", "QQQ", "IWM", "DIA", "MDY"]
RSI_LEN = 2  # the strategy's definition, not a tuned parameter


def _rsi(c):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / RSI_LEN, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / RSI_LEN, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def weights(panel, entry, trend, exit_ma):
    out = pd.DataFrame(0.0, index=panel.close.index, columns=INDEXES)
    for s in INDEXES:
        c = panel.close[s]
        rsi = _rsi(c).to_numpy()
        sma = c.rolling(trend, min_periods=trend).mean().to_numpy()
        exit_sma = c.rolling(exit_ma, min_periods=exit_ma).mean().to_numpy()
        px = c.to_numpy()
        held, pos = False, np.zeros(len(c))
        for i in range(len(c)):
            if np.isnan(px[i]):
                held = False
                continue
            if held and px[i] > exit_sma[i]:
                held = False
            elif not held and rsi[i] < entry and px[i] > sma[i]:
                held = True
            pos[i] = 1.0 if held else 0.0
        out[s] = pos / len(INDEXES)
    return out
