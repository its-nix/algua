---
name: funnel-eda
description: Use when a funnel idea failed or passed and we need to know why, or after each batch of ideas - runs `algua funnel eda` on the VPS (where the licensed data is) and reads its views (growth and drawdown, R per trade, year, hour, weekday, side, calm/wild days, how trades ended, costs, excursions, coin flip, late entry, nearby settings, losing streaks) to diagnose an idea.
---

# Funnel EDA

`algua funnel eda` draws one page per idea and one per batch from the funnel's ledger, the idea's
frozen code and the research panel. It shows why an idea's numbers are what they are. It decides
nothing: the verdict is the screen's (`algua/funnel/steps.py`), and the page shows the recorded
checks as they are.

## When

- An idea failed the first test or the screen and someone asks why (which check, and what in its
  trades made it fail).
- An idea passed the screen: look for the patterns below before anyone reads more into it.
- After each batch (`algua funnel work`): run `--batch` and write the counts and lessons into the
  batch's write-up under `docs/research/` (rule 13), as words and aggregate numbers only.

## Hard limits

- **Training years only.** The default window is `steps.TRAINING` (the training years). The
  command refuses any window that reaches the validation year (from 2023-11-26, a gate before the
  exam) or the sealed years (from 2024-11-26). Never work around this.
- **Pages stay in the data folder.** They are derived from licensed data. Never commit them, attach
  them, paste them into a prompt for an idea-writing model, or put them in the Ideas sheet. Quote
  only words and aggregate R numbers in a write-up, never prices.
- **No new trials.** Nearby settings come only from the screen's ledger rows. Do not score new
  settings to "complete" the table; a changed setting is a new idea (rules 4 and 5).
- **Heavy work runs on the VPS**, never on the owner's Mac. The Mac has no licensed data.
- A pattern below is a reason to look, not a fix. With `MAX_FIXES = 0` there are no fixes now; a
  lesson becomes a new idea through the funnel, with its own trial count.

## Run it on the VPS

The idea's code was written by a model, so by default each idea runs in the funnel's jail
(bwrap, no network) and writes its views to a scratch folder of its own. The page is then drawn
outside the jail, from plain numbers and words only. `--here` runs the code in your own process:
only for code you have read.

```bash
ssh vps 'sudo -n -u algua sh -c "cd /home/algua/Projects/algua && \
  PATH=/usr/local/libexec/algua:\$PATH ALGUA_FUNNEL_PANEL=/home/algua/algua-data/funnel/panel \
  nice .venv/bin/algua funnel eda <idea>"'
# every idea in the ledger, then index.html across them:
#   ... nice .venv/bin/algua funnel eda --batch
# a narrower window inside the training years:
#   ... nice .venv/bin/algua funnel eda <idea> --start 2015-01-01 --end 2019-01-01
```

Output goes to `$ALGUA_DATA_DIR/funnel/eda/` (by default `/home/algua/algua-data/funnel/eda/`,
which the agent sandbox hides from idea writers): `<idea>.html`, `<idea>.json` and, for
`--batch`, `index.html`. The command prints JSON with the paths; for the batch also the failed
checks, the pattern counts and the ideas whose rule broke. To diagnose, read `<idea>.json` on the
VPS (`jq '.views.headline, .views.flags'`); the owner opens the HTML.

## Read each view

All R is net of costs and **per filled trade first**; a number marked "total" is a sum over the
window. The owner's rule: every strategy at least 2R, so read R per trade and payoff before totals.

| View | What it shows | What it tends to reveal |
| --- | --- | --- |
| Headline | Trades, R per trade, payoff (average win ÷ average loss), win rate, cost per trade, total, deepest drawdown, longest losing streak | Payoff under 2 fails the screen. R per trade under `detectable_r` (in the JSON) is too small for the screen to see at this many trades |
| Funnel checks | The ledger's checks for the last step reached, pass or fail | The first failing check is the question to answer below. Under the bar, the screen records only `t_at_bar` |
| Growth with drawdown | Summed daily R and its fall from the high | A profit made in one stretch, long flat years, or a drawdown a funded account could not survive |
| R per trade | Histogram of each trade's net R | A 2R idea piles near −1 and at +2 or more. A pile between 0 and +1 means time exits close trades early |
| By year | R per trade each year | One year making most of the profit (flag `one_year`), or a decay in later years |
| By entry hour (Chicago) | R per trade by the decision minute's hour | One hour making all the profit (`one_hour`): the real idea may be "that hour", or it is luck in one hour |
| By weekday | R per trade by the session's end day | A single weekday doing the work is usually noise ("a horoscope") |
| Long against short | R per trade per side | Long-only profit in rising years is drift, not signal (`long_side_only`); check it against the coin flip |
| Calm against wild days | R per trade on each kind of day | Only one kind pays (`one_kind_of_day`): the idea may be a regime bet |
| By market | R per trade per market | One market carries the rest (`profit_without_best_market` fails) |
| How trades ended | Target, stop, time exit, force flat; entries that expired unfilled | Mostly stopped (`mostly_stopped`), or more time exits than targets with payoff under 2 (`time_trims_wins`) |
| Costs | Cost per trade, gross against net, cost share of gross profit | Costs eating a tight stop: over 0.1R a trade (`costs_over_limit`), or gross profit turning into a net loss (`costs_eat_edge`) |
| Against and for us | Each trade's furthest move against and for us before it closed | Losers that were 1R up first (`losers_were_winning`): the exit gives back gains. Winners that went far against first: the stop is wider than it needs to be, or luck |
| Coin flip and late entry | The idea's own trades with a fair coin for the side (1,000 draws), and decided 1, 5 and 15 minutes later | A coin doing as well (`coin_as_good`): the side adds nothing, and the timing or exits do the work. A one-minute delay losing (`late_entry_fades`): the edge lives in one minute and will not survive real fills |
| Nearby settings | Two thirds and three halves of each setting, as the screen scored them (totals) | A cliff: one neighbour losing while the idea wins means the setting was picked from noise. Shown only for ideas that reached the screen, on the whole training years |
| Losing streaks | Losing trades in a row, by length | A long streak a funded account's daily or total loss limit would end |

## Diagnose an idea

1. Read the failing check, then the view that explains it (cost checks → Costs; coin flip →
   Coin flip and Long against short; payoff → R per trade and How trades ended).
2. Read the flags in `views.flags`, and confirm each in its view before you believe it.
3. Say what the idea's trades show, in plain words, with R per trade and the trade counts. Say
   when a part has too few trades to mean anything (under about 20).
4. For a batch, say where most ideas fail (`failed_checks`) and which patterns repeat
   (`patterns`), so the next batch's cards avoid them. Write that into `docs/research/`.
