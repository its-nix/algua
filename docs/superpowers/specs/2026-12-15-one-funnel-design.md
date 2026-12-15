# One funnel: from idea to passed exam

**Status: draft for the owner's approval (2026-12-15).** Nothing here is built until the owner approves it.
When adopted it replaces the idea loop and lessons of [the self-improving
funnel](2026-12-08-self-improving-futures-funnel.md) (§§3, 5.3 and 5.8). The data rules and `AGENTS.md`
stay, except where private records need new wording (section 6).

## 1. Why

Of the first 857 ideas scored, 6 passed the screen, which is what luck alone gives. None passed the exam.
The first cause below is measured; the second is our judgement:

- **Ideas were too small for their costs.** The best documented intraday effects are real before costs but
  earn less than one round trip ([record](../../research/2026-12-14-intraday-momentum-cost-check.md)).
- **Ideas were one-shot.** A model wrote code at once, for one market and one part of the day. Nobody
  challenged the idea first, and nobody studied its losing trades afterwards.

The owner wants maximal creativity at the start, strategies refined on training data, and both joined in one
flow. Correct matters more than fast. The destination is funded accounts.

## 2. Goals and limits

**Goals**
1. Ideas that are clearly better than random ones, measured, not hoped.
2. Strategies that pass the screen and the exam honestly, ready for the owner's paper track.
3. One flow in which every idea has one history, from first sentence to verdict.

**Not goals now:** combining several weak strategies, genetic search, machine-learning models, order-book
data, live trading. The owner builds the paper track separately.

**It would be a failure if** it produced more passes by making passing easier, if refinement became fitting
the past, or if it grew into machinery that delays the first real batch.

**Fixed constraints:** no purchases; no licensed prices in prompts or in the repository; research never
reads the sealed years; the 2.70 screen bar stays.

## 3. The arena

**First: trades a funded account allows.** A position may open any time after the evening open (17:00
Chicago) and must be closed by 15:00 the next afternoon. Today the engine sees only 08:30 to 15:00. The
longer day matters because moves grow with time while the cost of a trade does not.

**Markets.** Nine are owned. Eight can be traded and examined: S&P, 10-year notes, crude oil, natural gas,
gold, copper, euro and yen. **Nasdaq is left out, even as an input:** our data stops where the sealed years
start, so the judge could never examine an idea that uses it. It joins if the owner ever buys those two
years. Copper's exam data ends on 2026-01-01: a copper-only idea must trade more often (30 days a year), and
a group carries on without copper after that date.

**Costs.** Each market is costed as its full-size or its micro contract, whichever is dearer per unit
traded, because funded accounts often need micros. Slippage is one tick, and two ticks outside the market's
main hours. As today, research restates costs at one recent price level, now one per market. The exam uses
actual costs.

**What the judge needs.** It gets its own private copy of the sealed years: full minute bars for the eight
markets from files we already own, and every outside series an idea uses. A trusted script installs them,
and research cannot read them. An input the judge cannot have is not allowed in an idea.

**Market groups.** The idea names its markets before any test: one market (only when the reason is specific
to it, such as a gas report), metals, energy, currencies, or all eight. A group is scored as one daily
result with equal risk per market. It must still make money without its best market.

**Second: slow strategies** (holding for days). See section 8.

## 4. The eight steps

| Step | What happens | Moves on when |
|---|---|---|
| 1. Create | Several models pitch many short ideas | a different model picks it as new and explainable |
| 2. Make the case | One page, before any code | every field is filled and the cost sum works |
| 3. Attack | A different model tries to kill it | no listed defect is proven |
| 4. First test | Early training years, one setting | there is a real effect before costs |
| 5. Refine | Study losing trades, at most 3 fixes | nothing more to fix, or 3 rounds used |
| 6. Screen | All training years | t of at least 2.70 and every honesty check |
| 7. Exam | Sealed years, once, by the blind judge | today's exam rule |
| 8. Paper, then funded | The owner's track | the owner's signature for real money |

**The years.** Training runs from June 2010 to November 2023. *Early* is up to the end of 2018. *Later* is
2019 to November 2023. The year after that was partly seen by earlier idea writers, so steps 1 to 6 report
it and never decide with it. The exam counts it in its total, as it does now.

### Step 1: Create

Five starting points get equal shares. The owner can also add a one-sentence idea at any time; it enters at
step 2.

1. **Unexpected links** (section 5). Find a connection nobody would guess, then explain it.
2. **Who is forced to trade.** Hedgers, index rolls, auctions, margin calls, fund flows, fixed clocks.
3. **Our own failures.** Effects that were real before costs but too small: when are they large?
4. **Outside sources.** The existing queue of papers and videos.
5. **Other fields.** A mechanism from biology, queueing, traffic, insurance or physics, translated into who
   trades and when.

**How a round works.** A writer model gets one starting point and its material. It pitches 20 ideas of one
sentence each. A different model picks the three that are furthest from everything already tried and that
still say who loses money to us. The writer turns those into cards. Pitching many and picking few is what
pushes past the first, obvious answers.

**What writers see:** a fact sheet computed from the early years only (typical move by market and half hour,
night against day, calm against wild days, report days, and the cost of a trade next to each), the list of
everything tried, and the lessons of section 6, with past results recomputed on the early years. They never
see prices, later-year numbers, the 2023–24 year or anything about exams.

**Models:** at least three families, taken from subscriptions already paid for. The server has Grok, GPT and
Kimi configured. The writer's family never picks or attacks its own idea. Claude stays out of steps 1 to 5,
so that it can review independently before the exam.

### Step 2: Make the case

The card is fixed before code exists and is never edited. Its fields:

- what happens, in two sentences, and **who pays us and why they keep doing it**;
- markets, entry time, exit time, direction, stop;
- **expected average gain per trade before costs, at least 3 times the cost of the trade,** with the
  arithmetic from the fact sheet;
- how often it trades: at least 20 separate days a year, or the exam cannot judge it;
- **what would prove it wrong,** and one extra prediction that must also hold if the story is true (for
  example "stronger when inventories are low").

### Step 3: Attack

The attacker may kill a card only by proving one of these: already tested; uses information not available at
the time; the cost sum is wrong; trades too rarely; needs data we do not have; nobody is named as paying.
**"This sounds unlikely" is not a reason.** It is written down and does not block, because strange ideas are
what we want. A card may be repaired once. The same attacker then checks that the code does what the card
says.

### Step 4: First test

Early years only, with the card's single setting. The idea goes on when its result before costs is positive
with t of at least 1, it beats random entry times, and it trades often enough. Costs are not decisive yet,
because refinement can remove bad trades but cannot create an effect that is absent. The extra prediction is
tested here too. If it fails, the idea is refined only when the card can still be true without it, and the
attacker decides that.

### Step 5: Refine

**The losing-trade report** (early years, statistics only) splits results by hour, weekday, calm or wild
market, with or against the recent trend, report days, market, long or short, and how the trade ended. It
shows whether losers were first in profit, and whether stopped trades then came back. Next to each split it
shows how large a difference luck alone would give.

**The fixes allowed,** one per round, each from a short fixed list of values:

1. fewer trades: a daily limit, or a pause after a loss;
2. only certain hours;
3. only calm or only wild markets;
4. skip, or only trade, report days;
5. another stop, target or exit time;
6. a stronger signal before entering;
7. only with or only against the recent trend;
8. long only or short only.

The refiner must give a market reason that fits the card. "It lost on Tuesdays" is not a reason.

**The check.** A fix is accepted only when it improves the average result per trade in the early years
**and** in the later years, and the idea still trades 20 days a year. The refiner is told only yes or no
about the later years. A refused fix uses up a round. Every attempt is a counted trial. An idea with no
accepted fix goes on as it was. Ideas from unexpected links follow a stricter version (section 5).

### Step 6: Screen

All training years, the refined setting, t of at least 2.70 after costs, and today's honesty checks. One
change: today the screen tries nine nearby settings and keeps the best. Now refinement does the choosing, so
the nearby settings only check stability: two thirds of them must make money. An idea refined to only calm
or only wild markets is not asked to profit in the other half. The fake ideas get the same allowance, so the
bar accounts for it. Results at double cost and without the best days are always shown to the owner.

Each report shows how many passes luck alone would give, next to the real count.

### Step 7: Exam

As today: a positive sealed result, t of at least 3 over research and sealed years together, at least 30
sealed trades, one attempt. One thing gets stricter: the 30 must be separate days, because eight markets
traded on one day are close to one bet. Before submission Claude, which has not touched the idea, reproduces
the result and looks for use of future information. Research sees only the totals.

## 5. Unexpected links

This is the owner's favourite kind of idea, and the easiest way to fool ourselves: compare enough things and
some will line up by accident. So the search is open, and the proof is stricter.

1. **Search.** A program, not a model, compares a fixed list of things known at a given time with what each
   market does *next* (the next hour, the rest of the day, the next day), on the early years only. The list
   is written down before the run. The first run uses what we hold: the eight markets, stock-sector and
   country funds, interest rates, credit and volatility indexes.
2. **Measure luck.** The same search runs on scrambled data, 200 times. The report gives the 30 strongest
   links that are larger than the cost of a trade, and how many such links scrambled data gives.
3. **Explain.** A writer takes a link, says who causes it, and adds a prediction the search did not show. No
   explanation means no card.
4. **Prove on other years.** The early years found the link, so they cannot also prove it. These ideas must
   pass a bar **on the later years alone** as well as 2.70 on all training years. To keep that proof clean,
   their fixes are accepted on the early years only, and the later years are opened once, at step 6.

Every compared pair is counted in the trial ledger. That raises the old lab's bar slightly. The bar here is
fixed, so it does not move.

**Then go wider,** with free data from outside markets: weather, electricity demand, shipping, page views. A
series is used only if we know what was published at the time, not a later corrected version. Each new set
is its own search.

## 6. One history and real lessons

Each idea has one record: card, attack, tests, each refinement round, verdict and the models that did it. A
failure returns to step 1 as one line: which step stopped it and why, with early-year numbers only. Exam
results never return, only the totals.

**This repository is public,** so a strategy that works would be published to everyone. Cards, code and full
records of new ideas therefore stay in the private folder on the server, with a daily copy to the owner's
Mac. Each batch still gets a public write-up in `docs/research/` with counts, failures and lessons. It gives
exam totals only and does not describe rules that passed the screen. **This changes the wording of
`AGENTS.md` rules 12 and 13** (where idea files live, and where full evidence is kept), so it needs the
owner's explicit yes.

## 7. Proof that the funnel itself is honest

Before the first real idea runs:

1. **Same answers as before.** The new engine trades eight markets and the long day. On the S&P day session
   it must give the same trade results as today's engine for all ideas already scored. The exam judge moves
   to the same code at the same time.
2. **Fake ideas go through everything.** Thousands of worthless ideas run through steps 4 to 7, with a
   refiner that always takes the best-looking fix and needs no reason. Worthless means exactly zero profit
   *after* costs, as when 2.70 was set. That is the harder test: ideas that merely lose their costs would
   fail too easily. At most 2% may pass the screen, the limit used to set 2.70. If more pass, refinement
   gets fewer fixes or rounds. If that is not enough, the bar rises, and the owner is told. The bar never
   goes below 2.70.
3. **Fake ideas with a real planted edge** show how many good ideas we would lose, and whether refinement
   helps or hurts them.
4. **Scrambled links** go through the same search, refinement and screen. They set the later-years bar of
   section 5, at the same 2% limit.

The method and limits are written down before these runs.

**The first batch is 100 cards,** 20 per starting point, and then the funnel stops and reports:

- how many reached each step, next to what fake ideas reach;
- **the main number:** for each starting point, the average t before costs of its original cards **on the
  later years**. A program computes it for every tested card, and only these averages are reported. Random
  ideas average zero. No starting point chose its ideas from those years, so the comparison is fair, and it
  shows whether ideas are better than random long before any exam could;
- about one screen pass is expected from luck, so one pass is not success.

A starting point still no better than random after 40 cards is paused. If none is better, the owner gets
that answer and we change the approach instead of running more.

## 8. Slow strategies, second

They start after the first batch is reported. They use the same eight steps and the 2.70 bar. More evidence
comes from one rule applied to many markets, and from longer free history where it exists. They need their
own fake-idea run, because trades overlap. They suit only the owner's own account, since the funded firms
checked do not allow holding for days. A short separate design covers them.

## 9. Build order

Each part is useful by itself and merges separately.

1. **Engine and judge:** eight markets, the long day, groups, and the same-answers check.
2. **Refinement:** the losing-trade report, the fixes, and the fake-idea runs.
3. **Front half:** fact sheet, pitching, cards, attack, idea records, first-batch report.
4. **Unexpected links:** the search and its scrambled runs.
5. **The first batch of 100.**

## 10. Left to the builder

File layout, storage format, prompts, exact values in the fix lists, how models are scheduled, and the
report's look. Reuse what exists: `algua/markets`, `algua/scoring`, the minute simulator, `run_agent.sh` and
its write wall, the source queue, the judge and the trial ledger. The fill and cost rules stay as they are,
extended to each market's own tick and fee.

## 11. Who decided what

**The owner decided:** the eight steps; refinement on training data inside the same flow; funded-style
trades first and slow ones second; the 2.70 bar; unexpected links as a favoured source; correct over fast.

**My calls, to check while reading:** early years end in 2018; three rounds and the eight fixes; the step 4
gate; the five starting points with equal shares; 100 cards before a stop; nearby settings no longer
compete; at least 20 trading days a year; dearer contract and two ticks at night; 30 separate days in the
exam; Nasdaq left out; new ideas kept out of the public repository; the 944 old ideas do not re-enter and
serve as lessons and as the engine check.
