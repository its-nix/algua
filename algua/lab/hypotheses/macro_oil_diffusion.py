"""Gradual diffusion of oil-price news: rising oil predicts weak equity returns."""

import pandas as pd

META = {
    "id": "macro_oil_diffusion",
    "family": "macro",
    "dataset": "etf_1d",
    "mechanism": "Investors under-react to the economic impact of oil-price shocks on non-oil "
    "firms; the cost increase is priced only gradually, so oil rises are followed by lower "
    "equity returns. Under-reacting equity holders pay you.",
    "source": "Driesprong, Jacobsen & Maat 2008 (JFE), Striking oil: another puzzle?",
    "params": {"lookback": 21},
}


def weights(panel, lookback):
    oil = panel.extra["fred"]["DCOILWTICO"]
    change = oil - oil.shift(lookback)  # level difference: robust to the April-2020 negative print
    w = pd.DataFrame(0.0, index=panel.close.index, columns=panel.close.columns)
    w["SPY"] = ((change <= 0) & change.notna()).astype(float)
    return w
