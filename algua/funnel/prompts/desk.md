**What the desk does by itself** (the same for every idea; do not describe it, code it or object to it):
- The order is a limit at the close of the minute that decides. It fills from the next minute on, only when the
  price trades through it. Unfilled, it waits until the idea's exit time or 14:50. No other order type exists.
- Stop and target count from that limit. A minute that touches both counts as the stop.
- Everything is closed by 14:55, or at the idea's own exit time. One position per market at a time, each with
  the same risk.

**What an idea can know when it decides:**
- today's one-minute bars of all eight markets, from 17:00 Chicago the evening before up to that minute;
- one-minute bars of up to 60 earlier sessions, without their dates;
- open, high, low, close and volume of up to 250 earlier sessions, and the 20-day average daily range;
- today's scheduled releases and the minute each comes out, from the official calendars: FOMC statements, CPI,
  payrolls, and 7-, 10- and 30-year Treasury auctions. Use these dates; do not work them out from a rule;
- how many trading sessions are left in the month after today, from the exchange's published holidays;
- today's date, so anything else that follows from a date: weekdays, expiries, foreign clocks. A calendar not
  listed above counts as its simple rule (gas storage: Thursdays 09:30 Chicago; crude stocks: Wednesdays 09:30;
  holidays that fall on known dates). A rare exception to such a rule does not matter.
