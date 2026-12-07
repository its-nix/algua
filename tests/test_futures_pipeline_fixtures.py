import pytest

from scripts.examples.futures_pipeline_fixtures import (
    DecisionPath,
    Signal,
    family_false_scale_rate,
    outcomes,
    replay,
    stress_noise,
)


def test_designated_policy_truth_at_first_scale_and_calendar_censoring():
    paths = [
        DecisionPath(True, 3, 4),
        DecisionPath(True, 4, 4),
        DecisionPath(True, None, None),
        DecisionPath(False, None, None),
        DecisionPath(True, 1, 1),
    ]
    assert outcomes(paths, 10) == {
        "true_promotions": 1,
        "false_promotions": 2,
        "post_decay_false_promotions": 1,
        "unconditional_true_power": 1 / 4,
        "screen_conditional_true_power": 1 / 3,
        "no_true_promotion_by_horizon": 3,
        "restricted_mean_wait_for_true_promotion": 8.25,
    }


def test_screen_all_null_family_even_when_only_last_policy_crosses():
    family = [DecisionPath(True, None, 1)] * 7 + [DecisionPath(True, 100, 1)]
    result = outcomes(family, 100)
    no_crossings = [DecisionPath(True, None, 1)] * 8
    multiple_hits = [DecisionPath(True, 100, 1)] * 8
    assert family_false_scale_rate([family, no_crossings, multiple_hits], 100) == 2 / 3
    assert result["false_promotions"] == 1
    assert result["unconditional_true_power"] is None
    assert result["screen_conditional_true_power"] is None


def test_conflicts_idle_overhead_and_intraday_halt_before_recovery():
    sessions = [
        [Signal("B", 0, (500,)), Signal("A", 0, (100, 50)), Signal("B", 1, (50,))],
        [],
        [Signal("A", 2, (800, -710, 400))],
        [Signal("A", 0, (200,))],
    ]
    result = replay(sessions, ("A", "B"))
    assert result["fills"] == 2
    assert result["slot_conflicts"] == 2
    assert result["halt_session"] == 3
    assert result["net_dollars"] == pytest.approx(50 - 710 - 2 * 3.70 - 4 * 7.50)
    assert result["max_drawdown"] == pytest.approx(1510)


def test_existing_drawdown_survives_idle_session_and_overhead_is_external():
    assert replay([[], [Signal("A", 1, (-2, 500))]], ("A",), prior_peak=1495) == {
        "fills": 1,
        "slot_conflicts": 0,
        "halt_session": 2,
        "max_drawdown": pytest.approx(1500.70),
        "net_dollars": pytest.approx(-20.70),
    }


@pytest.mark.parametrize("dependent", [False, True])
def test_variance_stress_changes_only_the_scale(dependent):
    normal = stress_noise(261126, 173, dependent=dependent, inflated=False)
    inflated = stress_noise(261126, 173, dependent=dependent, inflated=True)
    assert inflated == pytest.approx([1.5 * value for value in normal])


def test_dependence_stress_preserves_marginal_variance_and_adds_within_block_covariance():
    # Fixed-seed moment smoke check. The design gives the exact generator moments.
    for dependent, target_cov in [(False, 0), (True, 1250)]:
        x = stress_noise(261126, 50_000, dependent=dependent, inflated=False)
        assert sum(v * v for v in x) / len(x) == pytest.approx(2500, abs=100)
        within = [x[i] * x[i + 1] for i in range(0, len(x), 5)]
        assert sum(within) / len(within) == pytest.approx(target_cov, abs=100)


def test_dollars_start_with_next_eligible_session_and_costs_span_whole_horizon():
    days = [[Signal("A", 0, (100,))], [], [Signal("A", 0, (15,))]]
    assert replay(days, ("A",), first_pilot_session=3)["net_dollars"] == pytest.approx(
        15 - 3.70 - 3 * 7.50
    )
    assert replay(days, ("A",), first_pilot_session=None)["net_dollars"] == -22.50
