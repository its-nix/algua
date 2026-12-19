"""The link search finds a planted link, sees nothing later, and scrambling breaks it."""

import json
from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from algua.funnel import fakes, links, panel, score, scrambled
from algua.markets.specs import CALIBRATED

AT = panel.index(10, 30)


@pytest.fixture(scope="module")
def planted():
    """Copper goes after 10:30 where gold went before it."""
    base = panel.synthetic(330)
    bars = np.array(base.bars["HG"])
    gold = base.bars["GC"]
    way = np.sign(gold[:, AT, 3] - gold[:, 0, 0])
    bars[:, AT + 1 :, :4] += (way[:, None] * 2 * np.arange(1, panel.MINUTES - AT))[:, :, None
                                                                                 ].astype(np.int32)
    return replace(base, bars={**base.bars, "HG": bars})


@pytest.fixture(scope="module")
def got(planted):
    return links.measure(score.Scorer(planted))


def test_a_planted_link_is_the_strongest_and_scrambling_breaks_it(got):
    best = links.strongest(links.strengths(got))
    assert "GC" in got.facts[best[0].fact].about and best[0].market == "HG" and best[0].t > 10
    assert links.MOMENTS[list(links.MOMENTS)[best[0].moment]] == AT
    assert len(best) == links.SHOWN
    pairs = [(x.fact, x.market) for x in best]
    assert max(pairs.count(x) for x in pairs) <= links.PER_PAIR
    assert not any(x.market in got.facts[x.fact].about for x in best)
    for shift in links.shifts(got, 3, 1):
        assert links.strongest(links.strengths(got, shift))[0].t < 6


def test_the_size_is_the_move_the_links_way(got):
    best = links.strongest(links.strengths(got))[0]
    assert links.size(got, best) > 50
    assert links.size(got, replace(best, t=-best.t)) == -links.size(got, best)


def test_what_is_known_uses_nothing_later(planted, got):
    later = {m: np.array(b) for m, b in planted.bars.items()}
    for b in later.values():  # the last session only: later ones use it as history
        b[-1, AT + 1 :, :4] += 500
    other = links.measure(score.Scorer(replace(planted, bars=later)))
    upto = [k for k, at in enumerate(links.MOMENTS.values()) if at <= AT]
    np.testing.assert_array_equal(other.known[:, upto, -1], got.known[:, upto, -1])
    assert (other.after[:, :, upto, -1] != got.after[:, :, upto, -1]).any()


def test_the_late_years_are_not_compared(got):
    half = replace(got, early=np.arange(len(got.early)) < 300)
    noisy = replace(half, after=np.where(half.early, got.after, 99.0))
    np.testing.assert_array_equal(links.strengths(half), links.strengths(noisy))


def test_the_report_puts_luck_next_to_the_real_search(got):
    out = links.search(got, 5, 1)
    assert out["strongest"] > out["by_luck_strongest"][2]
    assert len(out["links"]) == links.SHOWN and "HG then tends to go" in out["links"][0]["text"]
    assert out["compared"] < len(got.facts) * len(CALIBRATED) * 15


def test_a_scrambled_idea_trades_the_link_its_early_way(planted, got):
    scorer = score.Scorer(planted)
    idea = scrambled.Scrambled.draw(scorer, got, 0, 0, 1, 0.3)  # unscrambled: the planted one
    result = scorer.score(idea.rule, idea.params, idea.markets, planted.days[0], planted.days[-1])
    assert idea.markets == ("HG",) and idea.link
    assert 0.2 < len(result.fills) / len(result.days) < 0.4
    assert result.gross.sum() > 0.5 * result.trades.sum() > 5


def test_a_scrambled_idea_goes_through_the_funnel_and_a_rerun_goes_on(tmp_path, monkeypatch):
    days = panel.synthetic(700, date(2017, 3, 1))  # its late years start in 2019
    monkeypatch.setattr(panel.Panel, "load", classmethod(lambda cls, path: days))
    monkeypatch.setattr(scrambled, "_open", None)
    monkeypatch.setattr(fakes, "first_test", lambda got: {"passed": True})  # worthless: on to 6
    monkeypatch.setattr(fakes, "ROUNDS", 1)
    draws = scrambled.link_draws(1, 1)
    scrambled._start(tmp_path)
    rows = [scrambled._work(x) for x in draws]
    for x, row in zip(draws, rows, strict=True):
        assert (row["seed"], row["often"]) == (x.seed, x.often) and len(row["screens"]) == 2
        assert row["first_test"] and "exam" not in row
    assert rows[0] == scrambled._work(draws[0])
    scorer, found, moved = scrambled._open
    idea = scrambled.Scrambled.draw(scorer, found, moved[0], draws[2].pick, 7, 1.0)
    strong = fakes.run(scorer, replace(idea, edge=0.5))["screens"][0]  # it reaches the bar
    assert strong["t"] > 2.7 and strong["late_t"] > 0
    assert "link_holds_later" not in strong["failed"]  # that bar is chosen later, from late_t
    out = tmp_path / "rows.jsonl"
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert scrambled.run_links(tmp_path, out, draws, 1) == rows  # nothing is run twice
    assert set(scrambled.link_bar(rows, 1)["by_often"]) == {"0.1", "0.3", "1.0"}


def test_the_link_bar_is_the_lowest_that_holds_at_every_frequency():
    def row(often, late_t, passed=True):
        return {"often": often, "first_test": True,
                "screens": [{"passed": passed, "late_t": late_t, "t": 3.0}]}

    rows = [row(o, 0.0, False) for o in (0.1, 0.3, 1.0) for _ in range(980)]
    rows += [row(0.1, 0.5) for _ in range(20)] + [row(0.3, 1.0 + k / 20) for k in range(20)]
    rows += [row(1.0, 0.5) for _ in range(20)]
    out = scrambled.link_bar(rows, 0)
    kept = out["by_often"]["0.3"]["pass_at_bar"]
    assert scrambled.upper95(kept, 1000) <= 0.02 < scrambled.upper95(kept + 1, 1000)
    assert 1.0 < out["bar"] < 2.0
