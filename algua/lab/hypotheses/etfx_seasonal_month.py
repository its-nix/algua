"""Return seasonality: assets that did well in this calendar month in past years do so again."""

import pandas as pd

META = {
    "id": "etfx_seasonal_month",
    "family": "seasonality",
    "dataset": "etf_1d",
    "mechanism": "Assets have recurring calendar-month risk exposures and demand (tax, fiscal-year, "
    "harvest/heating, index-rebalance and dividend cycles), so an asset's relative return in the "
    "same calendar month of previous years predicts its relative return this month, within its "
    "asset class. Paid by investors whose calendar-driven flows are predictable but not "
    "arbitraged across classes.",
    "source": "Keloharju, Linnainmaa & Nyberg 2016, Return Seasonalities (JF); Heston & Sadka 2008",
    "params": {"years": 5},
}

GROUPS = {
    "us_equity": "SPY QQQ IWM DIA MDY IWD IWF IWN IWO",
    "sectors": "XLB XLE XLF XLI XLK XLP XLU XLV XLY XLRE XLC",
    "countries": "EFA EEM EWJ EWG EWU EWC EWA EWZ EWH EWT EWY FXI EWW EWS EWP EWI EWQ EWL EWN "
    "EWD INDA",
    "bonds": "SHY IEI IEF TLT TIP LQD HYG EMB AGG MUB",
    "commodities": "GLD SLV USO UNG DBA DBC DBB GDX",
    "currencies": "UUP FXE FXY FXB FXA FXC FXF",
    "real_estate": "VNQ IYR",
}


def weights(panel, years):
    close = panel.close
    month = pd.Series(close.index.year * 12 + close.index.month, index=close.index)
    first = (month.diff() != 0).to_numpy()
    mclose = close[first]  # close of the first bar of each month = our rebalance price
    # Row k: return held from the first bar of month k-1 to the first bar of month k
    # (complete at the close of the first bar of month k, i.e. known when we decide).
    mret = mclose.pct_change(fill_method=None)
    # Holding month k is that month's first bar -> next month's first bar; its same-calendar-month
    # history is the rows labelled k+1-12j, i.e. mret shifted by 12j-1 rows.
    lags = [mret.shift(12 * j - 1) for j in range(1, years + 1)]
    seasonal = sum(lags) / years  # NaN until `years` full histories exist
    out = pd.DataFrame(0.0, index=mclose.index, columns=close.columns)
    for members in GROUPS.values():
        cols = [c for c in members.split() if c in close.columns]
        s = seasonal[cols]
        n = s.notna().sum(axis=1)
        z = s.sub(s.mean(axis=1), axis=0).where(n >= 3, 0.0).fillna(0.0)
        long, short = z.clip(lower=0), -z.clip(upper=0)
        long = long.div(long.sum(axis=1).where(lambda x: x > 0), axis=0).fillna(0.0)
        short = short.div(short.sum(axis=1).where(lambda x: x > 0), axis=0).fillna(0.0)
        out[cols] = 0.5 * (long - short)
    total = out.abs().sum(axis=1)
    out = out.div(total.where(total > 0), axis=0).fillna(0.0)
    return out.reindex(close.index).ffill()
