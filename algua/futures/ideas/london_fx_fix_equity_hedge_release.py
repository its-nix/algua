"""A currency benchmark deadline, distinct from the European equity close."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "london_fx_fix_equity_hedge_release",
    "family": "flow",
    "mechanism": "Global equity allocators synchronizing currency conversion to the London "
    "FX fix may temporarily hedge equity risk in US futures. Fade the pre-fix displacement "
    "after fixing completes, when those bridging hedges can be removed; the payer is "
    "currency-benchmark execution, not the later European stock auction.",
    "source": "Original cross-asset transmission hypothesis; WMR Closing Spot Rates "
    "16:00 Europe/London benchmark (LSEG WMR FX Benchmarks methodology). No FX data "
    "are available, so the hedge direction is only a price-impact proxy.",
    "params": {"move_min": 12, "stop": 32, "target": 56},
}


def rule(bars, ctx, p):
    for i, bar in enumerate(bars):
        local = bar.end.astimezone(ZoneInfo("Europe/London"))
        if local.hour != 16 or local.minute != 5 or i < 20:
            continue
        # 15:45--16:00 London; wait past the fixing window before proposing entry.
        move = _t(bars[i - 5].close) - _t(bars[i - 20].close)
        residual = _t(bar.close) - _t(bars[i - 20].close)
        if abs(move) < p["move_min"] or move * residual <= 0:
            return []
        return [Candidate(i, -1 if move > 0 else 1, p["stop"], p["target"])]
    return []
