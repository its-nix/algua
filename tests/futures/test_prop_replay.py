"""Prop-firm rule replay on invented daily P&L."""

from algua.futures.prop_replay import Phase, Rulebook, best_size, replay, run_phase

CHALLENGE = Phase(target=3000, max_loss=2000, trailing="eod", lock=100, daily_loss=1000,
                  daily_loss_hard=False, best_day_share=None)
FUNDED = Phase(target=2600, max_loss=2000, trailing="eod", lock=100, daily_loss=1000,
               daily_loss_hard=False, best_day_share=None)
BOOK = Rulebook(name="demo", source="test", checked="2026-12-08", fee=100.0, max_micros=10,
                challenge=CHALLENGE, funded=FUNDED, split=0.9, payout_from=2100.0,
                payout_cap=1200.0)


def test_trailing_floor_follows_the_peak_then_locks():
    rule = Phase(**{**CHALLENGE.__dict__, "daily_loss": None})
    # Up 1,500 then down 1,999: still alive (floor -500); a further -2 breaches.
    assert run_phase(rule, [1500, -1999])[0] == "open"
    assert run_phase(rule, [1500, -1999, -2])[0] == "fail"
    # Once the peak passes 2,100 the floor locks at +100 instead of trailing to +200.
    assert run_phase(rule, [900, 900, 400, -2050])[0] == "open"
    assert run_phase(rule, [900, 900, 400, -2100])[0] == "fail"


def test_soft_daily_limit_caps_the_day_and_hard_limit_fails():
    assert run_phase(CHALLENGE, [-5000])[0] == "open"  # capped at -1,000, floor is -2,000
    hard = Phase(**{**CHALLENGE.__dict__, "daily_loss_hard": True})
    assert run_phase(hard, [-1000])[0] == "fail"


def test_consistency_delays_the_pass():
    rule = Phase(**{**CHALLENGE.__dict__, "best_day_share": 0.4})
    assert run_phase(rule, [3000, 100])[0] == "open"
    assert run_phase(rule, [1300, 900, 900, 300])[:2] == ("pass", 4)


def test_replay_reports_payout_and_purchase_bar():
    steady = [300.0] * 400
    out = replay(BOOK, steady, micros=1, stride=50)
    assert out["pass_rate"] == 1.0 and out["first_payout_rate"] == 1.0
    assert out["expected_first_payout"] == 0.9 * (2700 - 2100)  # first day at or over 2,600
    assert out["meets_purchase_bar"]
    losing = replay(BOOK, [-300.0] * 400, micros=1, stride=50)
    assert losing["pass_rate"] == 0.0 and losing["expected_net_of_fee"] == -100.0


def test_best_size_scans_every_multiple():
    out = best_size(BOOK, [30.0, -20.0] * 300, stride=40)
    assert [r["micros"] for r in out["sizes"]] == list(range(1, 11))
    assert out["best"]["micros"] >= 1


def test_repo_rulebooks_load():
    from pathlib import Path

    from algua.futures.prop_replay import load

    books = load(Path(__file__).resolve().parents[2] / "deploy" / "futures" / "prop_firms.yaml")
    fn = books["fundednext-50k-rapid-daily"]
    assert fn.challenge.target == 3000 and fn.funded.lock == 100 and fn.max_micros == 40
