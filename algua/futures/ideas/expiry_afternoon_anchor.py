"""Expiry-day hedging toward an observed midday anchor, not an assumed strike."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "expiry_afternoon_anchor",
    "family": "event",
    "mechanism": "If monthly PM-expiring option inventory leaves dealers long gamma, their "
    "delta hedges oppose afternoon displacement from midday value. Fade that displacement "
    "toward a frozen midday volume-weighted anchor; directional late traders would pay.",
    "source": "Original hypothesis; Ni, Pearson and Poteshman (2005) expiration price effects; "
    "Cboe SPX/SPY expiration conventions, https://www.cboe.com/tradable_products/sp_500/"
    "spx_options/specifications/. Third Fridays only; holiday-shifted expiries omitted.",
    "params": {"distance_min": 8, "stop": 40},
}


def rule(bars, ctx, p):
    if len(bars) <= 299:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() != 4 or not 15 <= day.day <= 21:
        return []
    # Freeze 11:30-12:30 CT value; do not let the subsequent displacement move it.
    window = bars[180:240]
    volume = sum(b.volume for b in window)
    if volume <= 0:
        return []
    anchor = sum(_t(b.close) * b.volume for b in window) // volume
    displacement = _t(bars[299].close) - anchor
    if abs(displacement) < p["distance_min"] or not displacement:
        return []
    return [Candidate(299, -1 if displacement > 0 else 1, p["stop"], abs(displacement))]
