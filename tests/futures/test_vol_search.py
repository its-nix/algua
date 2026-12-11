"""Equal-risk scoring of one idea on invented sessions."""

import json
from datetime import date

import numpy as np
import pytest

from algua.futures import screen_v3 as v3
from algua.futures import vol_search as vs
from algua.futures.intraday_ideas import Candidate, _replay
from algua.futures.intraday_search import contexts
from algua.futures.price_partitions import PartitionDates
from algua.futures.synthetic_sessions import synthetic_sessions

SPLIT = PartitionDates(date(2010, 6, 6), date(2023, 11, 26), date(2024, 11, 26),
                       date(2026, 11, 26))


@pytest.fixture(scope="module")
def data():
    sessions = {**synthetic_sessions(70, date(2023, 8, 1)),
                **synthetic_sessions(5, date(2024, 1, 2))}
    return sessions, contexts(sessions)


def fixed(bars, ctx, p):
    return [Candidate(p["at"], 1, p["stop"], p["target"])]


PARAMS = {"at": 60, "stop": 40, "target": 80}


def test_fixed_ticks_are_resized_to_adr_and_results_are_in_r(data):
    sessions, ctx = data
    s = vs.score(sessions, SPLIT, fixed, PARAMS, ctx)
    assert s.converted == ("stop", "target")
    assert len(s.days) == 55 and s.train.sum() == 50 and s.daily.shape == (7, 55)
    day, adr = s.days[3], s.adr[3]
    stop, target = v3.from_legacy(40, adr), v3.from_legacy(80, adr)
    assert stop != 40
    episode = _replay(vs.ROW, sessions[day], Candidate(60, 1, stop, target))
    assert s.daily[0, 3] == pytest.approx(v3.net_r(episode, stop))


def test_distances_a_rule_already_scales_are_left_alone(data):
    def scaled(bars, ctx, p):
        return [Candidate(60, 1, 20 + bars[0].start.day, p["target"])]

    sessions, ctx = data
    assert vs.score(sessions, SPLIT, scaled, {"target": 80}, ctx).converted == ("target",)


def test_a_broken_setting_counts_as_a_loser_and_a_broken_base_raises(data):
    def late(bars, ctx, p):
        return [Candidate(p["at"], 1, 40, 80)]

    sessions, ctx = data
    s = vs.score(sessions, SPLIT, late, {"at": 300}, ctx)  # 450 is past the last bar
    assert list(s.errors) == [2] and not s.daily[2].any()
    with pytest.raises(IndexError):
        vs.score(sessions, SPLIT, late, {"at": 500}, ctx)


def test_sealed_sessions_are_refused(data):
    sessions = synthetic_sessions(25, date(2024, 12, 2))
    with pytest.raises(ValueError, match="train and validation"):
        vs.score(sessions, SPLIT, fixed, PARAMS, contexts(sessions))


def test_verdict_reports_the_kept_setting_and_the_exam_inputs(data):
    sessions, ctx = data
    s = vs.score(sessions, SPLIT, fixed, PARAMS, ctx)
    got = vs.verdict(s)
    best = s.grid.index(got["params"])
    assert got["train_t"] == pytest.approx(max(v3.t_stats(s.daily[:, s.train])), abs=0.01)
    n, total, squares = got["research"]
    assert (n, total) == (55, pytest.approx(s.daily[best].sum()))
    assert squares == pytest.approx(np.square(s.daily[best]).sum())
    assert got["converted"] == ["stop", "target"]
    assert json.loads(json.dumps(got)) == got  # the ledger stores it
