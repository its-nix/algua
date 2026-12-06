"""Price/funding disagreement predicts a slow forced short-covering episode."""

import pandas as pd

META = {
    "id": "cry_short_crowding_release",
    "family": "event",
    "dataset": "crypto_1d",
    "mechanism": "Persistent negative funding reveals shorts paying to stay exposed. If price "
    "nevertheless breaks its monthly high, stressed shorts may cover for several days; their "
    "forced purchases pay a long position. Unlike funding carry, this is a breakout-triggered "
    "covering event, not continuous ranking of funding rates.",
    "source": "Original crowded-short disagreement hypothesis; funding is only a positioning proxy",
    "params": {"funding_days": 7, "breakout_days": 28, "hold_days": 7},
}


def weights(panel, funding_days, breakout_days, hold_days):
    close = panel.close
    # Funding is aligned to the position charged, not publication time; two daily
    # bars of lag ensure every settlement in the observed aggregate has occurred.
    funding = panel.extra["funding"].reindex_like(close).shift(2)
    crowded = funding.rolling(int(funding_days)).max().lt(0)
    breakout = close.gt(close.shift(1).rolling(int(breakout_days)).max())
    eligible = panel.volume.rolling(20).median().ge(20_000_000)
    entry = crowded & breakout & eligible
    out = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    # Fixed per-symbol capital, no redistribution when only a few names trigger.
    for symbol in close:
        remaining = 0
        for i in range(len(close)):
            if pd.isna(close[symbol].iloc[i]) or not eligible[symbol].iloc[i]:
                remaining = 0
            elif remaining == 0 and entry[symbol].iloc[i]:
                remaining = int(hold_days)
            if remaining > 0:
                out.iloc[i, out.columns.get_loc(symbol)] = 1 / len(close.columns)
                remaining -= 1
    return out.where(close.notna())
