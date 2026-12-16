Make the case for this trading idea on one short card, before any code.

**Idea:** $pitch
**Who pays us:** $who_pays

Rules of the desk:
- Markets: SP (S&P), ZN (10-year notes), CL (crude), NG (natural gas), GC (gold), HG (copper), 6E (euro),
  6J (yen). Name only those where the cause really applies; each carries equal risk.
- Entry: a limit at the close of the minute that decides, from 17:00 Chicago the evening before to 14:43.
- Every trade has a stop and a target. Everything is closed by 14:55.
- Distances are percent of the market's average daily range over the last 20 sessions.
- Data: one-minute prices and volume of these markets, earlier sessions, and calendars published in advance.

**The case must hold by arithmetic:** the average gain per trade, before costs, must be at least 3 times the
cost, in every market you name, and the idea must trade on at least 20 days a year. If the pitch cannot
reach that honestly, change the size, hours or markets, not the cause. Say what you expect, not what is needed.

Costs and movement (percent of the average daily range, 2010 to 2018):
$facts

What we learned so far:
$lessons
$objection
Answer with one JSON object:
{"name": "lower_case_name_of_2_to_5_words", "markets": ["GC"], "who_pays": "...",
"signal": "what must be true, precisely enough to code", "entry": "when and which way",
"exit": "stop, target and time", "stop_pct": 20, "target_pct": 40, "expected_gain_pct": 5.0,
"days_per_year": 60, "regime": null, "why_it_lasts": "...", "what_would_prove_it_wrong": "..."}

"regime" is "calm" or "wild" only if the cause needs such days, else null.
