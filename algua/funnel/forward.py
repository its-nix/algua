"""The forward exam of a tagged idea (spec 2026-12-19, option A): sessions after its code froze.

An idea built from outside material (``funnel.tag``) never takes the sealed exam, since the
material may describe those years. Its submission carries the ledger's freeze time instead, and the
judge scores it under ``RULE`` on the sessions that open after that time, and on no other. It is
judged once, at the first run that sees ``MIN_DAYS`` separate forward sessions with a filled trade;
later data never judges it again. Until then it is waiting, never a pass. With fewer a year after
its first forward session, it is retired as inconclusive.

``OWNED`` is the first date after the judge's owned data. The judge's panel is built through it
(``algua funnel build-panel --for-judge``), and each monthly top-up moves it on, in the same change
as the data, so the judge refuses a panel that falls short of it. The sealed exam keeps its own
window, ``exam.SEALED`` to ``exam.END``, on a panel cut at ``exam.END`` as before.
"""

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from algua.markets.specs import CT
from algua.scoring.exam import FORWARD_LUCK, forward_rule

# Every market the judge holds runs through 2026-11-25 (NQ alone runs to 2026-12-18), so no forward
# session is owned yet; the first monthly top-up (spec, step 5) moves this on with the data.
OWNED = date(2026, 11, 26)
HOLD = timedelta(days=365)  # from the first forward session: retired after this with too few
RULE = forward_rule(1.65)  # the owner's bar (2026-12-19), inherited on purpose
OPEN = time(17)  # a session opens at 17:00 Chicago time on the evening before its date


def check(hold: Any) -> None:
    """Refuse a forward hold the judge could not place in time."""
    if not isinstance(hold, dict) or set(hold) != {"frozen"} or not isinstance(hold["frozen"], str):
        raise ValueError("a forward hold is exactly the ledger's frozen time")
    try:
        zoned = datetime.fromisoformat(hold["frozen"]).tzinfo is not None
    except ValueError:
        zoned = False
    if not zoned:
        raise ValueError("frozen is the ledger's freeze time, with its time zone")


def first(frozen: str) -> date:
    """The first session that opens after the freeze; never the one dated on the freeze day."""
    at = datetime.fromisoformat(frozen).astimezone(ZoneInfo(CT))
    return at.date() + timedelta(days=1 if at.time() < OPEN else 2)


def window(doc: dict[str, Any], sealed_end: date) -> tuple[date, date]:
    """The sessions ``[first, end)`` the judge may score now; empty before any are owned. The
    freeze time comes from the research side, so a forward window never starts inside the sealed
    years (before ``sealed_end``), whatever time a submission claims."""
    start = max(first(doc["forward"]["frozen"]), sealed_end)
    return start, min(OWNED, start + HOLD)


def due(doc: dict[str, Any], sealed_end: date) -> bool:
    start, end = window(doc, sealed_end)
    return start < end


def short(doc: dict[str, Any], sealed_end: date, days: int, sessions: int) -> dict[str, Any]:
    """Too few traded sessions: retired once its year is owned, else waiting (nothing recorded)."""
    start, _ = window(doc, sealed_end)
    if OWNED < start + HOLD:
        return {}
    return {"verdict": "inconclusive", "rule": RULE, "days": days, "sessions": sessions,
            "retired": True}


def counts(rows: list[dict[str, Any]], waiting: int) -> dict[str, Any]:
    """Forward verdicts, and the passes luck alone would give were every judged idea worthless."""
    mine = [r["verdict"] for r in rows if r.get("rule") == RULE]
    judged = mine.count("pass") + mine.count("fail")
    return {"rule": RULE, "judged": judged, "pass": mine.count("pass"),
            "expected_by_luck": round(FORWARD_LUCK * judged, 2),
            "inconclusive": mine.count("inconclusive"), "error": mine.count("error"),
            "waiting": waiting}
