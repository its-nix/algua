# Fake ideas with market and stop entries

## Preregistration

**Committed 2026-12-18, before any fake idea with a market or stop entry was scored.** The engine now has market
and stop entries (`funnel-engine-2`, `algua/funnel/engine.py`). The screen's bar of 2.70 was set on fake ideas that
entered with a limit ([result](2026-12-16-funnel-fake-ideas-result.md)). Question: with the other two entries, how
often does a worthless idea pass the screen?

**The run.** The preregistered fake-idea run ([preregistration](2026-12-16-funnel-fake-ideas-preregistration.md)),
unchanged except in three ways:

1. The fake idea enters with a market order, or with a stop order 10% of the average daily range past the decision
   close (`beyond`, a setting the screen's nearby check moves like any other).
2. No fixes (`--rounds 0`): `MAX_FIXES` is 0, so the screen at zero fixes is the only rate that decides anything.
3. Worthless cells only, 1,000 ideas in each of the six (`--power 0`). Each entry type has its own seeds.

Command, on the research server, research panel 2010-06 to 2023-11:
`algua funnel fakes --out <file> --ideas 1000 --power 0 --rounds 0 --entry market` (and `--entry stop`).

**Rule.** The same bound as before: in every cell, the one-sided 95% upper bound of the share passing the screen must
be at most 2%. If a cell is above it, this note says so and the bar is not changed here: that is the owner's call.

**Reported, never used to choose:** the share passing the first test, and the imitated exam for the ideas that pass.

## Result

To be added when the run ends.
