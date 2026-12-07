from collections import Counter

import pytest

from scripts.ibkr_probe.replay import replay
from scripts.ibkr_probe.scenarios import scenarios


def test_catalog_covers_every_card_on_both_sides():
    traces = list(scenarios())
    keys = {(t["case"], t["variant"], t["side"]) for t in traces}
    assert len(traces) == len(keys)
    assert {t["case"] for t in traces} == {f"P{i:02d}" for i in range(1, 14)}
    assert set(Counter((t["case"], t["variant"]) for t in traces).values()) == {2}
    assert {t["side"] for t in traces} == {"long", "short"}
    assert len({t["intended"]["S"]["ocaGroup"] for t in traces}) == len(traces)


@pytest.mark.parametrize("trace", list(scenarios()), ids=lambda t: t["episode"])
def test_simulated_trace_matches_card(trace):
    result = replay(trace)
    assert result["verdict"] == trace["expected_verdict"], result
    needs_response = any(e["kind"] == "block" for e in trace["events"])
    assert result["response"] == ("pass" if needs_response else "not_required"), result
    if trace["expected_verdict"] == "inconclusive":
        assert result["slot_occupied"]
    if trace["expected_verdict"] == "pass":
        assert result["position_path"][-1] == 0
        assert not result["slot_occupied"]
