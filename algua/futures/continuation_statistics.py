"""Statistical checks for the synthetic H4 continuation experiment."""

from datetime import date
from math import ceil
from statistics import StatisticsError, correlation


def similarity(left: list[int], right: list[int]) -> float | None:
    try:
        return correlation(left, right)
    except StatisticsError:
        return None


def deletion(pnl: dict[date, int]) -> str:
    days = sorted(pnl)
    quarters = {(day.year, (day.month - 1) // 3) for day in days}
    if len(quarters) < 4:
        return "insufficient"
    values = [pnl[day] for day in days]
    total = sum(values)
    robust = total > sum(sorted(values, reverse=True)[: ceil(len(days) * 0.05)])
    for year, quarter in quarters:
        robust &= total > sum(
            pnl[d] for d in days if (d.year, (d.month - 1) // 3) == (year, quarter)
        )
    blocks = [sum(values[len(days) * i // 4 : len(days) * (i + 1) // 4]) for i in range(4)]
    return "pass" if robust and sum(x > 0 for x in blocks) >= 3 else "fail"


def placebo_passes(paired_differences: list[int]) -> bool:
    # On the stationary fixture either timestamp has exactly the same H3 economics.
    return bool(paired_differences) and all(x == 0 for x in paired_differences)
