**What the desk does by itself** (the same for every idea; do not describe it, code it or object to it):
- The entry is one of three orders, chosen by the idea. A limit (the usual one) at the close of the minute that
  decides fills from the next minute on, only when the price trades back through it: it buys a pullback. A market
  order fills at the open of the next minute that trades. A stop order a set number of ticks beyond that close, in
  the trade's direction, fills when the price reaches it, or at the open if the price jumps past it: it buys a
  breakout. Market and stop orders pay one more tick of slippage on the fill in the market's main hours and two outside
  them, on top of any on the exit. An unfilled
  order waits until the idea's exit time or 14:50. No other order type exists.
- Stop and target count from the fill price. A minute that touches both counts as the stop.
- Everything is closed by 14:55, or at the idea's own exit time. One position per market at a time, each with
  the same risk.

**What an idea can know when it decides:**
- today's one-minute bars of all eight markets, from 17:00 Chicago the evening before up to that minute;
- one-minute bars of up to 60 earlier sessions, without their dates;
- open, high, low, close and volume of up to 250 earlier sessions, and the 20-day average daily range;
- today's date, so anything that follows from a date: weekdays, month ends, expiries, foreign clocks. A calendar
  counts as its simple rule (gas storage: Thursdays 09:30 Chicago; crude stocks: Wednesdays 09:30; payrolls: first
  Friday 07:30; holidays that fall on known dates). A rare exception to such a rule does not matter.
