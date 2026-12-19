"""Which ideas are tagged (spec 2026-12-19, option A): built from outside material, so the sealed
years are not blind to them, and they take a forward exam instead (``funnel.forward``).

``reading`` ideas come from a paper, video or post, and owner rows from anything the owner read,
unless the row's ``from`` says ``blind``. The other themes see no outside material: ``links`` reads
only our own research panel. Any theme not known to be blind is tagged: the safe default. The
funnel copies the tag into its ledger at an idea's first test; after that only the ledger counts.
"""

from typing import Any

BLIND = frozenset({"forced", "failures", "other_fields", "links", "blind"})


def tagged(theme: str) -> bool:
    return theme not in BLIND


def hold(origin: dict[str, Any]) -> dict[str, str] | None:
    """What a submission carries to the judge for an idea with this ledger ``origin``."""
    return {"frozen": origin["frozen"]} if origin["tagged"] else None
