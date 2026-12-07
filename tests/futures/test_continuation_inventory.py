import asyncio
from datetime import timedelta
from random import Random

import pytest

from algua.futures.continuation import Policy, evaluate
from scripts.examples import futures_continuation as smoke


@pytest.fixture(scope="module")
def batch(tmp_path_factory):
    root = tmp_path_factory.mktemp("h4")
    return [smoke.fixture(root, day) for day in smoke.DAYS]


def test_losing_and_inactive_sessions_belong_to_the_same_inventory(batch, tmp_path, monkeypatch):
    # A traded session with stationary closing prices never reaches the entry band.
    with monkeypatch.context() as patch:
        patch.setattr(Random, "randint", lambda self, a, b: 0)
        inactive = smoke.fixture(tmp_path, smoke.DAYS[0])
    fixtures = [inactive, *batch[1:]]
    rows = evaluate(fixtures, smoke.SPLIT)
    base = next(row for row in rows if row["recipe"]["policy"] == vars(Policy()))
    sessions = base["sessions"]
    day = sessions[smoke.DAYS[0].isoformat()]
    assert (day["fills"], day["net_cents"], day["information_units"]) == (0, 0, 0)
    assert base["recipe"]["expected_sessions"] == [
        (d.isoformat(), smoke.SPLIT.partition(d)) for d in smoke.DAYS
    ]

    worst = min(smoke.DAYS, key=lambda d: sessions[d.isoformat()]["net_cents"])
    assert sessions[worst.isoformat()]["net_cents"] < 0
    incomplete = [f for d, f in zip(smoke.DAYS, fixtures, strict=True) if d != worst]
    with pytest.raises(ValueError, match="declared H4 session"):
        evaluate(incomplete, smoke.SPLIT)


def test_duplicate_extra_and_substituted_sessions_rejected(batch, tmp_path):
    extra = smoke.fixture(tmp_path, smoke.DAYS[-1] + timedelta(days=1))
    for invalid in ([*batch, batch[0]], [*batch, extra], [*batch[:-1], extra]):
        with pytest.raises(ValueError, match="declared H4 session"):
            evaluate(invalid, smoke.SPLIT)


def test_smoke_rejects_incomplete_batch_before_submission(batch, monkeypatch):
    inputs = dict(zip(smoke.DAYS, batch, strict=True))
    monkeypatch.setattr(smoke, "DAYS", smoke.DAYS[1:])
    monkeypatch.setattr(smoke, "fixture", lambda root, day: inputs[day])
    with pytest.raises(ValueError, match="declared H4 session"):
        asyncio.run(smoke.smoke("unused"))
