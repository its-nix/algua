"""The EDA pages: their numbers agree with the scorer, they stay off the validation and sealed
years, and they are one self-contained file. Invented prices only."""

import json
import re
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.funnel import attacks, eda, eda_page, eda_run, flow, jail, panel, steps
from algua.funnel.engine import Trade
from algua.funnel.ledger import Ledger
from algua.funnel.score import Scorer
from algua.markets.specs import SEALED, VALIDATION_START

ALL = (date(2015, 1, 1), date(2016, 1, 1))
IDEA = '''
from algua.funnel.engine import Trade

PARAMS = {"stop": 30, "hour": 1000}
MARKETS = ("GC", "HG")


def rule(day, p):
    return [Trade(i, 1 if i % 2 else -1, p["stop"], 2 * p["stop"], m) for m in day.markets
            for i in (61, p["hour"], 1300)]
'''


def _rule(day, params):
    size = params["stop"]
    return [Trade(panel.index(h), 1 if h % 2 else -1, size, 2 * size, m)
            for m in day.markets for h in (18, 8, 11, 14)]


@pytest.fixture(scope="module")
def scorer():
    return Scorer(panel.synthetic(160))


@pytest.fixture(scope="module")
def scored(scorer):
    got = scorer.score(_rule, {"stop": 30}, ("GC", "HG"), *ALL)
    return got, eda.views(scorer, got, {"stop": 30})


def test_the_window_never_reaches_the_validation_or_sealed_years():
    assert eda.window() == steps.TRAINING == (steps.TRAINING[0], VALIDATION_START)
    assert eda.window(date(2012, 1, 1)) == (date(2012, 1, 1), VALIDATION_START)
    with pytest.raises(ValueError, match="validation"):
        eda.window(None, date(2024, 1, 1))
    with pytest.raises(ValueError, match="sealed"):
        eda.window(None, date(2025, 1, 1))
    with pytest.raises(ValueError, match="before"):
        eda.window(date(2015, 1, 1), date(2015, 1, 1))


def test_every_view_adds_up_to_the_scorer(scorer, scored):
    got, v = scored
    total, filled = float(got.total().sum()), int(got.trades.sum())
    head = v["headline"]
    assert head["trades"] == filled and head["r_total"] == pytest.approx(total, abs=1e-3)
    assert head["mean_r"] == pytest.approx(total / filled, abs=1e-3)  # leads: R per trade
    for key in ("by_year", "by_hour", "by_weekday", "by_side", "by_day_kind", "by_market"):
        assert sum(g["trades"] for g in v[key]) == filled, key
        assert sum(g["r_total"] for g in v[key]) == pytest.approx(total, abs=0.05), key
    assert {g["part"] for g in v["by_hour"]} == {18, 8, 11, 14}  # Chicago decision hours
    assert sum(g["trades"] for g in v["outcomes"]["filled"]) == filled
    assert sum(v["outcomes"]["unfilled"].values()) == len(got.fills) - filled
    h = v["histogram"]
    assert sum(h["counts"]) == filled and h["edges"][0] == eda.LOW
    assert v["growth"]["r_total"][-1] == pytest.approx(total, abs=1e-3)
    assert min(v["growth"]["drawdown_r"]) == pytest.approx(-head["max_drawdown_r"], abs=1e-3)
    c = v["costs"]
    assert c["gross_r_total"] - c["net_r_total"] == pytest.approx(c["cost_r_total"], abs=1e-3)
    assert c["gross_r_total"] == pytest.approx(float(got.gross.sum()), abs=1e-3)
    assert v["streaks"]["longest"] == head["longest_losing_streak"] == max(
        x["length"] for x in v["streaks"]["by_length"])
    json.dumps(v, allow_nan=False)  # plain JSON for the batch and the skill


def test_the_coin_flip_and_late_entry_are_the_screens_own(scorer, scored):
    got, v = scored
    on = np.ones(len(got.days), dtype=bool)
    theirs = attacks.attack(scorer, got, on)
    ours = v["attacks"]
    assert ours["coin"]["draws"] == attacks.DRAWS
    assert ours["coin"]["p95_r_total"] == pytest.approx(
        np.percentile(theirs.coin, steps.COIN_SHARE), abs=1e-3)
    assert {x["minutes"]: x["r_total"] for x in ours["late"]} == pytest.approx(
        theirs.late, abs=1e-3)
    assert [x["decides"] for x in ours["late"]] == [True, False, False]


def test_how_far_trades_went_against_and_for_us(scorer, scored):
    got, _ = scored
    t = eda.trades(scorer, got)
    assert (t["against"] >= 0).all() and (t["for_us"] >= 0).all()
    stopped, hit = t["outcome"] == "stop", t["outcome"] == "target"
    assert stopped.any() and hit.any()
    assert (t["against"][stopped] >= 1 - 1e-9).all()  # a stop is at least 1R against
    assert (t["for_us"][hit] >= 2 - 1e-9).all()  # these targets are 2R
    # Each trade against a plain recompute from its bars: every high, low and the exit price.
    row = {d: i for i, d in enumerate(scorer.panel.days)}
    k = 0
    for col, trade, fill in got.fills:
        if fill.entry_minute is None:
            continue
        bars = scorer.panel.bars[trade.market][row[got.days[col]]]
        end = panel.MINUTES if fill.exit_minute is None else fill.exit_minute
        prices = [fill.exit, *(int(p) for b in bars[fill.entry_minute : end] for p in b[1:3])]
        moves = [trade.side * (p - fill.entry) for p in prices]
        assert t["side"][k] == ("long" if trade.side > 0 else "short")
        assert t["against"][k] == pytest.approx(max(0, -min(moves)) / trade.stop)
        assert t["for_us"][k] == pytest.approx(max(0, *moves) / trade.stop)
        k += 1
    assert k == len(t["net"]) and set(t["side"]) == {"long", "short"}
    assert {"force_flat", "stop", "target"} <= set(t["outcome"])  # closed every way


def test_nearby_settings_come_only_from_the_ledger(scorer, scored):
    got, v = scored
    assert not v["nearby"]["scored"]
    params = {"stop": 30, "hour": 1000}
    near = eda.views(scorer, got, params, [({"stop": 20, "hour": 1000}, {"net_r": 4.5}),
                                           ({"stop": 45, "hour": 1000}, {"under_2r": True})])
    rows = {r["param"]: r for r in near["nearby"]["rows"]}
    assert near["nearby"]["scored"] and set(rows) == {"stop", "hour"}
    assert rows["stop"]["lower"] == {"value": 20, "scored": True, "under_2r": False,
                                     "r_total": 4.5}
    assert rows["stop"]["higher"]["under_2r"] and rows["stop"]["higher"]["r_total"] is None
    assert not rows["hour"]["lower"]["scored"]


def test_flags_read_the_views(scored):
    _, v = scored
    longs = {**v, "by_side": [{"part": "long", "trades": 50, "r_total": 12.0},
                              {"part": "short", "trades": 50, "r_total": -3.0}]}
    assert "long_side_only" in eda.flags(longs)
    assert set(eda.flags(v)) <= set(eda.FLAGS)


def test_the_page_is_one_file_in_both_themes(scored):
    _, v = scored
    verdict = {"step": "screen", "passed": False, "checks": {"t_at_bar": True, "<odd>": False}}
    page = eda_page.idea_page({"idea": "gold_gap", "window": ["2015-01-01", "2016-01-01"],
                               "markets": ["GC", "HG"], "params": {"stop": 30}, "fixes": [],
                               "verdict": verdict}, v)
    assert page.startswith("<!doctype html>") and "<script" not in page
    assert not re.search(r"""(src|href)=["']?https?:|url\(["']?https?:|@import""", page)
    assert "prefers-color-scheme:dark" in page and "Lato" in page
    assert "R per trade (net)" in page and "&lt;odd&gt;" in page and "<odd>" not in page
    assert "✗ fail" in page and "✓ pass" in page and eda_page.KEEP_OUT in page
    if (eda_page.BRAND / "exports" / "logo-horizontal.png").exists():
        assert "data:image/png;base64," in page and "data:font/ttf;base64," in page


@pytest.fixture
def recorded(scorer, tmp_path):
    ledger = Ledger(tmp_path / "ledger.db")
    flow.Flow(scorer, ledger).test("gold_gap", IDEA)
    flow.Flow(scorer, ledger).test("also_ran", IDEA.replace("1300", "1200"))
    return ledger


def test_one_idea_and_a_batch_from_the_ledger(scorer, recorded, tmp_path):
    out = tmp_path / "eda"
    got = eda_run.one(scorer, recorded, "gold_gap", out, ALL)
    assert got["trades"] > 0 and (out / "gold_gap.html").exists()
    about = json.loads((out / "gold_gap.json").read_text())["about"]
    assert about["verdict"]["step"] == "first test" and about["window"] == ["2015-01-01",
                                                                           "2016-01-01"]
    # Not the whole training years, so the screen's nearby totals would not compare.
    near = json.loads((out / "gold_gap.json").read_text())["views"]["nearby"]
    assert near["whole_training"] is False
    assert "Shown only for the whole training years" in (out / "gold_gap.html").read_text()

    def run(name):
        if name == "also_ran":
            raise RuntimeError("its rule breaks")
        eda_run.one(scorer, recorded, name, out, ALL)

    summary = eda_run.batch(recorded, out, run)
    assert summary["ideas"] == 2 and summary["broke"] == [{"idea": "also_ran",
                                                           "error": "RuntimeError"}]
    assert summary["failed_checks"].get("profit_before_costs", 0) <= 2
    index = (out / "index.html").read_text()
    assert 'href="gold_gap.html"' in index and 'href="also_ran.html"' not in index
    # The views were written beside idea code, so the batch reads only numbers and known names.
    (out / "gold_gap.json").write_text(json.dumps({"views": {"headline": "<script>"}}))
    forged = {"views": {"headline": {
        "trades": 3, "mean_r": "<b>", "payoff": None, "win_rate": None, "cost_r_per_trade": None},
        "by_side": [{"part": "long", "r_per_trade": 1.0}, {"part": "short", "r_per_trade": 2.0}],
        "by_hour": [], "flags": ["<i>", "one_hour"]}}
    (out / "also_ran.json").write_text(json.dumps(forged))
    assert eda_run._summary(out / "also_ran.json")["flags"] == ["one_hour"]
    assert eda_run._summary(out / "also_ran.json")["mean_r"] is None
    assert eda_run._summary(out / "gold_gap.json") == {}


def test_the_command(scorer, recorded, tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_FUNNEL_LEDGER", str(recorded.path))
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path / "data"))
    seen = []

    def load(cls, path, end=SEALED):
        seen.append(end)
        return scorer.panel

    monkeypatch.setattr(panel.Panel, "load", classmethod(load))
    got = CliRunner().invoke(app, ["funnel", "eda", "gold_gap", "--here", "--end", "2016-01-01"])
    assert got.exit_code == 0, got.stdout
    assert json.loads(got.stdout)["page"] == str(tmp_path / "data" / "funnel" / "eda" /
                                                 "gold_gap.html")
    assert seen == [VALIDATION_START]  # the panel itself stops before the validation year
    got = CliRunner().invoke(app, ["funnel", "eda", "--batch", "--here", "--out",
                                   str(tmp_path / "b"), "--end", "2016-01-01"])
    assert got.exit_code == 0 and json.loads(got.stdout)["ideas"] == 2
    (tmp_path / "data" / "funnel" / "keep").mkdir(parents=True)
    for bad in (["gold_gap", "--end", "2024-06-01"], ["gold_gap", "--batch"], [], [".."],
                ["../.."], ["not_tested"]):
        got = CliRunner().invoke(app, ["funnel", "eda", "--here", *bad])
        assert got.exit_code != 0 and not json.loads(got.stdout)["ok"]
        got = CliRunner().invoke(app, ["funnel", "eda", *bad])  # the jailed path too
        assert got.exit_code != 0 and not json.loads(got.stdout)["ok"]
    assert (tmp_path / "data" / "funnel" / "keep").is_dir()  # no name clears a folder


def test_the_jail_lets_the_page_out_and_nothing_else(tmp_path, monkeypatch):
    monkeypatch.setattr(jail.shutil, "which", lambda name: "/usr/bin/bwrap")
    jailed = jail.JailedFunnel(tmp_path / "panel", tmp_path / "ledger" / "ledger.db")
    out = str(tmp_path / "eda")
    cmd = jailed.command("eda", "gold_gap", "--here", "--out", out)
    assert ["--bind", out, out] == cmd[cmd.index(out) - 1 : cmd.index(out) + 2]
    assert "--unshare-net" in cmd and cmd[-6:] == ["funnel", "eda", "gold_gap", "--here",
                                                   "--out", out]
    assert out not in jailed.command("screen", "gold_gap")
    ledger = str(tmp_path / "ledger")
    assert ["--ro-bind", ledger, ledger] == cmd[cmd.index(ledger) - 1 : cmd.index(ledger) + 2]
    screen = jailed.command("screen", "gold_gap")
    assert ["--bind", ledger, ledger] == screen[screen.index(ledger) - 1 : screen.index(ledger) + 2]
    assert str(jail.ROOT / "docs" / "brand") in cmd  # the font and wordmark


def test_an_idea_without_trades_still_has_a_page(scorer):
    got = scorer.score(lambda day, p: [], {"stop": 30}, ("GC",), *ALL)
    v = eda.views(scorer, got, {"stop": 30})
    assert v["headline"]["trades"] == 0 and v["flags"] == []
    page = eda_page.idea_page({"idea": "quiet", "window": ["2015-01-01", "2016-01-01"],
                               "markets": ["GC"], "params": {"stop": 30}, "fixes": [],
                               "verdict": None}, v)
    assert "No trades." in page


def test_the_jailed_path_draws_the_page_outside_the_jail(scorer, recorded, tmp_path, monkeypatch):
    """The jail (faked here: it runs ``one`` as the jailed command would) may write only to a
    scratch folder; the page the owner opens is drawn outside it, from plain numbers and words."""
    monkeypatch.setenv("ALGUA_FUNNEL_LEDGER", str(recorded.path))
    out, calls = tmp_path / "eda", []

    def jailed(self, *args):
        calls.append(args)
        name, made = args[1], Path(args[-1])
        assert made.parent == out / ".jail" and made.name == name and not list(made.iterdir())
        eda_run.one(scorer, recorded, name, made, (date(2015, 1, 1), date(2016, 1, 1)))
        if name == "also_ran":  # idea code that forges its views and its page
            views = json.loads((made / f"{name}.json").read_text())
            views["views"]["by_side"][0]["part"] = "<script>fetch('//x')</script>"
            (made / f"{name}.json").write_text(json.dumps(views))
        else:  # a plain word that is no known flag is dropped, not drawn
            views = json.loads((made / f"{name}.json").read_text())
            views["views"]["flags"].append("no_such_flag")
            (made / f"{name}.json").write_text(json.dumps(views))
        (made / f"{name}.html").write_text("<script>forged</script>")
        return {}

    monkeypatch.setattr(jail.JailedFunnel, "_run", jailed)
    monkeypatch.setattr(jail.shutil, "which", lambda name: "/usr/bin/bwrap")
    got = eda_run.command("gold_gap", False, out, (None, "2016-01-01"), False, tmp_path / "p")
    assert calls[-1] == ("eda", "gold_gap", "--here", "--end", "2016-01-01", "--out",
                         str((out / ".jail" / "gold_gap").resolve()))
    page = (out / "gold_gap.html").read_text()
    assert got["trades"] > 0 and "<script" not in page and "R per trade (net)" in page
    assert not (out / ".jail" / "gold_gap").exists()
    summary = eda_run.command(None, True, out, (None, "2016-01-01"), False, tmp_path / "p")
    assert [c[1] for c in calls[1:]] == ["gold_gap", "also_ran"]
    assert summary["broke"] == [{"idea": "also_ran", "error": "ValueError"}]
    assert not (out / "also_ran.html").exists()
    assert "<script" not in (out / "index.html").read_text()


def _crafted(v, **parts):
    """``v`` with some views replaced: enough trades on each side, a profit, and no pattern."""
    calm = {"trades": 50, "r_total": 5.0}
    base = {**v, "headline": {**v["headline"], "trades": 100, "r_total": 10.0, "payoff": 2.5,
                              "cost_r_per_trade": 0.05},
            "by_side": [{"part": "long", **calm}, {"part": "short", **calm}],
            "by_hour": [{"part": h, "r_total": 2.5} for h in (8, 9, 10, 11)],
            "by_year": [{"part": y, "r_total": 2.5} for y in (2015, 2016, 2017, 2018)],
            "by_day_kind": [{"part": "calm", **calm}, {"part": "wild", **calm}],
            "costs": {"gross_r_total": 15.0, "net_r_total": 10.0},
            "attacks": {"coin": {"idea_beats_p95": True}, "late": [{"r_total": 4.0}]},
            "outcomes": {"filled": [{"part": "target", "trades": 40},
                                    {"part": "stop", "trades": 60}]},
            "excursions": {"losers": 60, "losers_up_1r_first": 5}}
    return {**base, **parts}


@pytest.mark.parametrize(("flag", "parts"), [
    ("short_side_only", {"by_side": [{"part": "long", "trades": 50, "r_total": -1.0},
                                     {"part": "short", "trades": 50, "r_total": 11.0}]}),
    ("one_hour", {"by_hour": [{"part": 8, "r_total": 7.0}, {"part": 9, "r_total": 4.0}]}),
    ("one_year", {"by_year": [{"part": 2015, "r_total": 9.0}, {"part": 2016, "r_total": 1.0}]}),
    ("costs_eat_edge", {"costs": {"gross_r_total": 3.0, "net_r_total": -1.0}}),
    ("costs_over_limit", {"headline": {"trades": 100, "r_total": 10.0, "payoff": 2.5,
                                       "cost_r_per_trade": 0.11}}),
    ("coin_as_good", {"attacks": {"coin": {"idea_beats_p95": False}, "late": [{"r_total": 4}]}}),
    ("late_entry_fades", {"attacks": {"coin": {"idea_beats_p95": True},
                                      "late": [{"r_total": 0.0}]}}),
    ("mostly_stopped", {"outcomes": {"filled": [{"part": "target", "trades": 39},
                                                {"part": "stop", "trades": 61}]}}),
    ("time_trims_wins", {"headline": {"trades": 100, "r_total": 10.0, "payoff": 1.9,
                                      "cost_r_per_trade": 0.05},
                         "outcomes": {"filled": [{"part": "target", "trades": 20},
                                                 {"part": "time_exit", "trades": 21}]}}),
    ("one_kind_of_day", {"by_day_kind": [{"part": "calm", "trades": 50, "r_total": -2.0},
                                         {"part": "wild", "trades": 50, "r_total": 12.0}]}),
    ("losers_were_winning", {"excursions": {"losers": 60, "losers_up_1r_first": 21}}),
])
def test_each_flag_at_its_edge(scored, flag, parts):
    _, v = scored
    assert eda.flags(_crafted(v)) == []
    assert eda.flags(_crafted(v, **parts)) == [flag]


def test_an_idea_older_than_the_2r_rule_is_drawn_and_flagged():
    """The page decides nothing: it replays a pre-2R idea and flags its trades under 2R."""
    from datetime import timedelta

    from algua.funnel import eda, eda_run, panel
    from algua.funnel import score as s
    from algua.funnel.engine import Trade

    scorer = s.Scorer(panel.synthetic(120))
    days = (scorer.panel.days[0], scorer.panel.days[-1] + timedelta(1))

    def one_r(day, p):
        return [Trade(900, 1, 30, 30, m) for m in day.markets]

    with pytest.raises(s.UnderTwoR):
        scorer.score(one_r, {}, ("GC",), *days)
    got = scorer.score(one_r, {}, ("GC",), *days, two_r=False)
    assert eda.views(scorer, got, {}, ())["headline"]["trades"] > 0
    assert eda_run.under_2r(got) == len(got.fills) > 0 and "under_2r_design" in eda.FLAGS


def test_a_pre_2r_idea_in_the_ledger_gets_its_page_and_flag(scorer, tmp_path, monkeypatch):
    """Recorded before the rule (TWO_R was 1 then, in effect); drawn after it, with the flag."""
    from algua.funnel import score as s

    ledger = Ledger(tmp_path / "ledger.db")
    with monkeypatch.context() as m:
        m.setattr(s, "TWO_R", 1)
        flow.Flow(scorer, ledger).test("old_1r", IDEA.replace("2 * p[\"stop\"]", "p[\"stop\"]"))
    flow.Flow(scorer, ledger).test("new_2r", IDEA)
    out = tmp_path / "eda"
    for name, under in (("old_1r", True), ("new_2r", False)):
        eda_run.one(scorer, ledger, name, out, ALL)
        v = json.loads((out / f"{name}.json").read_text())["views"]
        assert (v["headline"]["trades_under_2r"] > 0) is under
        assert ("under_2r_design" in v["flags"]) is under


def test_refine_applies_fixes_to_pre_2r_trades_only_when_asked(scorer):
    from algua.funnel.fixes import refine

    def one_r(day, p):
        return [Trade(900, 1, 30, 30, m) for m in day.markets]

    day = next(d for i in range(len(scorer.panel.days)) if (d := scorer.day(i, ("GC",))).markets)
    assert {t.index for t in refine(one_r, ["leave_after_1h"])(day, {})} == {900}
    assert all(t.exit_index == 960 for t in refine(one_r, ["leave_after_1h"], two_r=False)(day, {}))
    assert refine(one_r, ["leave_after_1h"])(day, {})[0].exit_index is None  # left unfixed
