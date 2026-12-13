"""Worker-prompt lessons stay bounded and aggregate-only."""

from algua.futures.lessons import TOP, render


def _idea(n, family="flow", t=1.0, failed=("train_t_at_bar",)):
    return {"id": f"idea_{n}", "family": family, "verdict": "rejected", "failed": list(failed),
            "train_r": 10.0 * t, "train_t": t, "train_trades": 100, "r_per_trade": t / 10,
            "control_r": 0.0, "validation_r": -1.0}


def _report(ideas):
    return {"screen": "v3", "t_min": 2.7, "ideas_scored": len(ideas), "candidates": [],
            "inactive": [], "total_trials": 999, "ideas": ideas}


def test_size_does_not_grow_with_the_ledger():
    small = render(_report([_idea(n, t=n / 100) for n in range(50)]), [])
    big = render(_report([_idea(n, t=n / 1000) for n in range(5000)]), [])
    assert len(big) < 1.3 * len(small)
    assert big.count("\n- idea_") == TOP


def test_validation_results_never_reach_the_worker():
    ideas = [dict(_idea(n, t=n / 10), validation_r=7.77) for n in range(30)]
    text = render(_report(ideas), [])
    assert "7.77" not in text and "validation" not in text.lower()


def test_families_sources_and_failures_are_summarized():
    ideas = [_idea(1, "flow", 2.0), _idea(2, "event", -1.0, ("calm_and_volatile",))]
    cycles = [{"source": {"kind": "paper"}, "from_source": ["idea_1"]},
              {"source": {"kind": "x"}, "from_source": []}]
    text = render(_report(ideas), cycles)
    assert "- flow: 1, 2.00, 100%, 100%" in text and "- event: 1, -1.00" in text
    assert "- paper: 1, 1, 2.00" in text and "- x: 1, 0, -" in text
    assert "train_t_at_bar 1" in text and "algua/futures/ideas/" in text
