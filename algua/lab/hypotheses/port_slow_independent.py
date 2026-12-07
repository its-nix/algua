"""One fixed portfolio, not a search across subsets or optimized allocations."""

import pandas as pd

from algua.lab.hypotheses import cal_halloween, rv_month_end_rebalance, rv_rsi2_index

META = {
    "id": "port_slow_independent",
    "family": "other",
    "dataset": "etf_1d",
    "mechanism": "Diversify liquidity provision to pension rebalancers, seasonal equity buyers, "
    "and forced index sellers. Independent demand clocks may offset each other's inactive "
    "periods; independence is a hypothesis, not an observed correlation claim.",
    "source": "Original combination of cycle-1 mechanisms; fixed ledger inclusion rule in note",
    "params": {"risk_window": 63, "sleeve_vol": 0.10},
}


def weights(panel, risk_window, sleeve_vol):
    # Include ONLY ETF close-to-close entries with printed placebo p <= .05,
    # alpha t >= 2 and positive validation Sharpe: these three, frozen now.
    modules = (cal_halloween, rv_month_end_rebalance, rv_rsi2_index)
    close = panel.close
    vol = close.pct_change(fill_method=None).rolling(int(risk_window)).std() * 252**0.5
    out = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    for module in modules:
        raw = module.weights(panel, **module.META["params"]).reindex(
            columns=close.columns, fill_value=0.0
        ).fillna(0.0)
        # Conservative perfect-positive-correlation risk bound, not fitted P&L risk.
        # Equal conditional risk budgets; unused/inactive budgets stay in cash.
        risk = (raw.abs() * vol).sum(axis=1, min_count=1)
        scale = (sleeve_vol / risk.where(risk > 0)).clip(upper=1).fillna(0)
        out += raw.mul(scale / len(modules), axis=0)
    return out.where(close.notna())
