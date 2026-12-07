"""Mandatory B1 desk exercises, independent of the synthetic trace generator."""

from collections import Counter
from collections.abc import Iterable

Key = tuple[str, str, str]

VARIANTS = {
    "P01": tuple(
        f"{component}-{point}"
        for component in ("gateway", "executor")
        for point in ("before-P", "after-P", "after-S", "after-L", "before-T", "after-T")
    ),
    "P02": ("unfilled-price-cross",),
    "P03": ("S-before-gat", "L-before-gat", "S-at-gat", "L-at-gat", "T-at-gat"),
    "P04": ("executor-down", "gateway-down"),
    "P05": ("owner-close", "strategy-flat", "daily-limit"),
    "P06": tuple(
        f"{role}-{point}"
        for role in "SL"
        for point in ("known", "before-ack", "before-ack-rejected", "working")
    )
    + ("T-working",),
    "P07": tuple(f"reject-{role}-before-fill" for role in "PSLT")
    + tuple(f"reject-{role}-exposed" for role in "SLTF")
    + ("client-cancel", "system-cancel"),
    "P08": (
        "disconnect-round-trip",
        "reset-round-trip",
        "weekly-login-round-trip",
        "restart-round-trip",
        "missing-history",
        "no-fill",
    ),
    "P09": ("expired", "late-fill"),
    "P10": ("winter", "summer", "early-close"),
    "P11": ("manual", "liquidation", "foreign-order"),
    "P12": ("halt-through-deadline",),
    "P13": ("unsupported-gat", "unsupported-oca", "stripped-parent", "stripped-group", "stop-held"),
}


def selected(key: Key, filters: tuple[str | None, ...]) -> bool:
    return all(want is None or want == got for want, got in zip(filters, key, strict=True))


def required(filters: tuple[str | None, ...]) -> set[Key]:
    keys = (
        (case, variant, side)
        for case, variants in VARIANTS.items()
        for variant in variants
        for side in ("long", "short")
    )
    return {key for key in keys if selected(key, filters)}


def discrepancies(expected: set[Key], observed: Iterable[Key]) -> dict[str, list[Key]]:
    counts = Counter(observed)
    return {
        "missing": sorted(expected - counts.keys()),
        "unexpected": sorted(counts.keys() - expected),
        "duplicates": sorted(key for key, count in counts.items() if count > 1),
    }
