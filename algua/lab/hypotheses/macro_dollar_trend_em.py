"""Dollar trend as global financial conditions: own EM equities + commodities when USD weakens."""

import pandas as pd

META = {
    "id": "macro_dollar_trend_em",
    "family": "macro",
    "dataset": "etf_1d",
    "mechanism": "A weakening broad dollar eases dollar-funding constraints for non-US borrowers "
    "and raises the dollar price of commodities; the funding cycle is persistent, so EM equities "
    "and commodities keep outperforming while the dollar trends down. Leveraged dollar borrowers "
    "who deleverage late pay you.",
    "source": "Avdjiev, Du, Koch & Shin 2019 (AER:Insights), The dollar, bank leverage and CIP; "
    "BIS 'dollar as barometer of risk appetite'",
    "params": {"lookback": 63},
}


def weights(panel, lookback):
    usd = panel.extra["fred"]["DTWEXBGS"]
    change = usd / usd.shift(lookback) - 1
    on = ((change < 0) & change.notna()).astype(float)
    w = pd.DataFrame(0.0, index=panel.close.index, columns=panel.close.columns)
    w["EEM"] = 0.5 * on
    w["DBC"] = 0.5 * on
    return w
