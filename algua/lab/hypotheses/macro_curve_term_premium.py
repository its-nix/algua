"""Bond term premium timing: hold IEF when the curve is steep relative to its own history."""

import pandas as pd

META = {
    "id": "macro_curve_term_premium",
    "family": "carry",
    "dataset": "etf_1d",
    "mechanism": "A steep yield curve signals a high bond risk premium: long-maturity yields embed "
    "compensation for duration risk that is later earned as excess return. Hedgers and "
    "duration-averse investors who sell long bonds when the curve is steep pay you.",
    "source": "Campbell & Shiller 1991 (RES) yield spreads and interest rate movements; Fama & "
    "Bliss 1987 (AER)",
    "params": {"median_window": 1260},
}


def weights(panel, median_window):
    slope = panel.extra["fred"]["T10Y3M"]
    ref = slope.rolling(median_window).median()
    w = pd.DataFrame(0.0, index=panel.close.index, columns=panel.close.columns)
    w["IEF"] = ((slope > ref) & ref.notna()).astype(float)
    return w
