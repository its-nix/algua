"""What a rule knows of the calendar: scheduled releases and the sessions left in the month."""

from collections import Counter
from datetime import date

import pytest

from algua.funnel import dates
from algua.funnel import panel as p
from algua.funnel import score as s


def test_releases_come_with_their_chicago_minute():
    assert dict(dates.releases(date(2015, 1, 9))) == {"nfp": p.index(7, 30)}
    assert dict(dates.releases(date(2015, 1, 28))) == {"fomc": p.index(13)}
    assert dict(dates.releases(date(2015, 1, 12))) == {}


def test_a_day_outside_the_listed_years_is_refused_not_quiet():
    for day in (date(2009, 12, 31), dates.LISTED[1]):
        with pytest.raises(ValueError, match="listed"):
            dates.releases(day)


def test_the_file_holds_scheduled_releases_only():
    rows = [(d, k) for d, found in dates._all().items() for k in found]
    assert all(d.weekday() < 5 for d, _ in rows)
    fomc = Counter(d.year for d, k in rows if k == "fomc")
    # Eight scheduled statements a year; in 2020 the March meeting was replaced by unscheduled ones,
    # which are left out.
    assert {y: n for y, n in fomc.items() if n != 8} == {2020: 7, 2026: 7}  # 2026: to November
    assert not [d for d, k in rows if k == "fomc" and d.year == 2020 and d.month == 3]
    # Each monthly release and auction twelve times a year; October 2025's CPI and jobs reports
    # were never published, and the file runs to November 2026.
    counts = Counter((k, d.year) for d, k in rows if k != "fomc")
    odd = {key: n for key, n in counts.items() if n != 12}
    assert odd == {("cpi", 2025): 11, ("nfp", 2025): 11, **{
        (k, 2026): 11 for k in dates.KINDS if k != "fomc"}}
    # Payrolls come out on a Friday, except around 4 July and where a shutdown moved them.
    assert sorted(str(d) for d, k in rows if k == "nfp" and d.weekday() != 4) == [
        "2013-10-22", "2014-07-03", "2015-07-02", "2020-07-02", "2025-07-03", "2025-11-20",
        "2025-12-16", "2026-02-11", "2026-07-02"]
    # The 2013 shutdown moved payrolls to the date BLS announced; the usual Friday is not there.
    assert "nfp" in dates.releases(date(2013, 10, 22)) and not dates.releases(date(2013, 10, 4))


@pytest.mark.parametrize("day, left", [
    (date(2015, 1, 30), 0), (date(2015, 1, 29), 1), (date(2015, 1, 31), 0),
    (date(2015, 12, 24), 4),  # Christmas is a regular holiday
    (date(2012, 10, 26), 3),  # the storm closings were announced only two days before
    (date(2018, 12, 4), 18),  # so was the day of mourning on 5 December
])
def test_sessions_left_in_the_month_follow_the_published_holidays(day, left):
    assert dates.sessions_left(day) == left


def test_a_rule_sees_the_same_fields_on_every_day():
    scorer = s.Scorer(p.synthetic(30, date(2015, 1, 5)))
    days = [scorer.day(i, ("GC",)) for i in range(len(scorer.panel.days))]
    friday = next(d for d in days if d.date == date(2015, 1, 9))
    assert dict(friday.events) == {"nfp": 870} and friday.month_end == 14
    assert [d.month_end for d in days if d.date.month == 1][-1] == 0
