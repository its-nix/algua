"""How often a worthless idea passes the screen by luck, as measured by the fake-idea runs.

Each figure is the run's worst cell: the share seen passing, and its one-sided 95% upper bound,
for 0 to 3 fixes where that was measured. ``funnel report`` adds one per tested idea, so a batch
shows how many passes luck alone would give.
"""

from collections.abc import Iterable

# Limit entries (docs/research/2026-12-16-funnel-fake-ideas-result.md), 0 to 3 fixes.
LUCK = ((0.004, 0.0091), (0.019, 0.0278), (0.029, 0.0393), (0.037, 0.0484))
# Link ideas, and the t they need on 2019 to 2023 alone (the links result).
LINK_LUCK = ((0.012, 0.0194), (0.012, 0.0194), (0.012, 0.0194), (0.01, 0.0169))
LINK_BARS = (1.85, 2.25, 2.25, 2.2)
# Market and stop entries, measured at zero fixes only
# (docs/research/2026-12-18-funnel-entry-fakes.md; owner, 2026-12-19: show the worse figure).
BY_ENTRY = {"limit": LUCK, "market": ((0.005, 0.0105),), "stop": ((0.008, 0.0144),)}


def shares(fixes: int, link: bool, entries: Iterable[str]) -> tuple[float, float] | None:
    """The worst figure among the idea's entries; for a link idea the link run's replaces the
    limit's. An entry the code does not fix (``unknown``) counts as the worst entry; code naming
    none uses a limit. None where no run measured an entry at that number of fixes: the report
    then gives none."""
    named = set(entries) or {"limit"}
    if "unknown" in named:
        named = set(BY_ENTRY)
    tables = [BY_ENTRY[e] for e in named if not (link and e == "limit")]  # the link run used limits
    tables += [LINK_LUCK] if link else []
    if any(fixes >= len(t) for t in tables):
        return None
    return max((t[fixes] for t in tables), key=lambda share: share[1])
