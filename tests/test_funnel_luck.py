from algua.funnel.luck import LINK_LUCK, LUCK, shares


def test_each_entry_gets_its_own_measured_luck():
    assert shares(0, False, set()) == LUCK[0]  # code that names no entry trades with a limit
    assert shares(0, False, {"limit"}) == LUCK[0]
    assert shares(0, False, {"limit", "market"}) == (0.005, 0.0105)  # the worse of the two
    assert shares(0, False, {"stop"}) == shares(0, False, {"unknown"}) == (0.008, 0.0144)
    assert shares(0, True, {"stop"}) == LINK_LUCK[0]  # the link run's figure is worse still
    assert shares(3, False, {"limit"}) == LUCK[3]
    assert shares(3, True, {"limit"}) == LINK_LUCK[3]  # the link run replaces the limit's
    assert shares(1, False, {"stop"}) is None  # never measured: the report gives none

