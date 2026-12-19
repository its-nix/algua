Write this trading idea as one Python file. Code what the card says; do not improve it.

The card:
$card

$desk

The file must trade the idea: never raise. On a day without enough history, return no trade; invent no
stand-in for missing data. Where the card asks for something an idea cannot know or the desk does by itself, code the nearest thing
that keeps the cause, and say so in one comment that starts with `# DIFFERS:`.

**The file** holds, in this order:
- `from algua.funnel.engine import Trade`, and numpy if needed; nothing else may be imported, except from
  the standard modules `datetime`, `calendar`, `zoneinfo` (clocks of other countries) and `math`.
- `PARAMS`: 2 to 4 whole numbers above zero, the settings that matter. Each is also tried at two thirds and
  three halves, so every value in between must make sense. Use percent or minutes.
- `MARKETS`: the card's markets, a tuple of strings.
- `SIGNAL = ("name", 1)`: the parameter that says how strong the signal must be, with 1 if a higher value
  is stricter and -1 if a lower one is. Leave it out only if the idea has no such setting.
- `REGIME = "calm"` or `"wild"` only if the card names one.
- `def rule(day, p):` returns a list of `Trade`. It is a pure function: no files, network, clock, randomness or
  state kept between calls.

**`day`**
- `day.date`: the date the session ends. It runs from 17:00 the evening before to 15:00, Chicago time.
- `day.events`: today's scheduled releases, each with the minute it comes out, such as `{"nfp": 870, "cpi": 870}`
  (07:30 Chicago); empty on a day without one. The names are `"fomc"` (the statement), `"cpi"`, `"nfp"` (payrolls),
  `"auction_7y"`, `"auction_10y"` and `"auction_30y"` (Treasury auctions, reopenings included). Use it for these
  releases; never work their dates out from the date.
- `day.month_end`: trading sessions left in the month after today: 0 on its last session, 1 on the one before.
- `day.markets`: those of MARKETS that trade today. Loop over it.
- `day.bars[m]`: an integer array of 1320 minutes x (open, high, low, close, volume). Prices are in ticks.
  Minute 0 is 17:00, 420 is 00:00, 840 is 07:00, 930 is 08:30, 1260 is 14:00. A minute without a trade has
  volume 0 and the last price. `day.bars` also has the other markets that are present: use `.get`.
- `day.adr[m]`: the average daily range of the last 20 sessions, in ticks.
- `day.wild[m]`: True when ranges have lately been above the market's one-year median.
- `day.history[m]`: up to 250 earlier sessions, oldest first: open, high, low, close, volume, contract id.
  Prices of two sessions compare only when the contract id is the same.
- `day.prior(m, back)`: that market's minute bars `back` sessions ago (1 to 60), or None.

**`Trade(index, side, stop, target, market, exit_index=None, trail=None, breakeven=None, entry="limit", offset=None)`**
- `index`: the minute that decides. **Use bars only up to and including it.** Later minutes are faked in a
  check, and a trade that changes is refused. The order fills from the next minute on.
- That minute needs volume above 0, or the trade is dropped. The last allowed index is 1303 (14:43).
- `side`: 1 or -1. Sizes are whole ticks of at least 1: `max(round(day.adr[m] * p["stop"] / 100), 1)`.
- **`target` is at least `2 * stop`** (the 2R rule); one trade under it stops the idea. Rounding can break
  it, so compute the stop first and take `max(round(...), 2 * stop)` for the target. An idea that exits with
  `trail` instead of a real target still sets a target, a far one; the screen then needs its average win to be
  at least twice its average loss.
- `exit_index`: leave at that minute's open; at least `index + 2`.
- `entry`: `"limit"` (a limit at the decision close: a pullback entry), `"market"` (the next minute's open) or
  `"stop"` (a breakout entry, `offset` whole ticks beyond the decision close in the trade's direction, for
  example `max(round(adr * p["beyond"] / 100), 1)`). Use the one the card's idea needs; `offset` only with
  `"stop"`.
- `market` is required. One position per market at a time; a later trade waits for the first to end.

A small example of the form:

```python
from algua.funnel.engine import Trade

PARAMS = {"move": 30, "stop": 20, "target": 40}
MARKETS = ("GC", "HG")
SIGNAL = ("move", 1)


def rule(day, p):
    out = []
    for m in day.markets:
        bars, adr = day.bars[m], day.adr[m]
        at = 900  # 08:00
        moved = bars[at, 3] - bars[0, 0]
        if bars[0, 4] and abs(moved) >= adr * p["move"] / 100:
            stop = max(round(adr * p["stop"] / 100), 1)
            target = max(round(adr * p["target"] / 100), 2 * stop)
            out.append(Trade(at, -1 if moved > 0 else 1, stop, target, m))
    return out
```
$problem
Answer with the Python file only.
