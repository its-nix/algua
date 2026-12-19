Make the case for this trading idea on one short card, before any code.

**Idea:** $pitch
**Who pays us:** $who_pays

Rules of the desk:
- Markets: SP (S&P), NQ (Nasdaq 100), ZN (10-year notes), CL (crude), NG (natural gas), GC (gold), HG (copper),
  6E (euro), 6J (yen). Name only those where the cause really applies; each carries equal risk.
- Entry: at a minute from 17:00 Chicago the evening before to 14:43.
- Every trade has a stop and a target, in percent of the market's average daily range of the last 20 sessions.
  **The target is at least twice the stop (2R)**: a card with `target_pct` under 2 x `stop_pct` is refused.
  An idea that exits with a trailing stop instead of a real target sets a far target; it counts as 2R only if
  its average win is at least twice its average loss after costs.
- **Simple:** one signal that follows from the cause, and at most one more condition. Every extra condition
  costs trades and is one more way to be right by luck.

$desk

**The size must be worth a test.** "expected_gain_pct" answers one question: **if the cause is right**, how far
does the price move our way on an average trade, before costs? It is your estimate of size, not a claim of
proof. Nobody has evidence yet, and the test decides whether the cause is right, so "unproven" is no reason
for a zero. Work it out from how much is traded, how long it lasts and how far the market moves in those hours.
- It must be at least 3 times the cost in every market you name, and the idea must trade on at least 20 days
  a year. If the pitch falls short, change the hours, the size, the markets or how often it happens, and keep the cause.
- If even a true cause would move the price too little, give that small number: the idea then stops here.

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
