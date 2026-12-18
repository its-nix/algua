---
type: learning
validity: provisional
owner: venture-lead
created: "2026-12-18"
updated: "2026-12-18"
sources:
  - "../sources/2026-12-18-new-sources/findings-method.md"
  - "../sources/2026-12-18-new-sources/findings-does-not-work.md"
  - "../sources/2026-12-18-new-sources/check.md"
  - "https://ftmo.com/en/trading-objectives/"
  - "../sources/2026-12-18-new-sources/findings-works.md"
  - "../sources/2026-12-18-new-sources/findings-mixed.md"
---
# Funded CFD accounts fit only part of our leads: no bonds, a financing charge on long holds, and rules that void bots

**PROVISIONAL.** Rule pages and price lists read on 2026-12-18; firms change them without notice.

## Lesson

Choose the venue before building a strategy for it. None of the five CFD prop firms re-checked lists a bond,
a long index position pays financing every night, and one firm checked (FundedNext) bans the bot and the
server at $50,000 and up; others reportedly do, not re-checked.
Month-end bond trades do not fit at CFD prop firms (futures prop firms reportedly carry bond futures but ban overnight holds; not re-checked), and slow trend fits only in part, where financing is waived or stops
are wide. Short holds in indices and FX are not ruled out by the rules read, but nothing here shows they pay,
and some firms ban very short or one-sided trading.

## Evidence

- No bond or Treasury CFD at FTMO (0 of 167 symbols), PipFarm, FundedNext, BrightFunded or The5ers. That
  removes the bond half of the month-end rebalancing lead and the sector where trend still paid best.
- FTMO's own symbol list charges a long US500 or US100 position overnight financing; the points per lot are
  exact, and at the index levels a research agent assumed that is about 7% to 8% a year (check.md, row 3a).
  In that agent's model, with a 1% to 2% stop, it costs about 0.3 R to 0.7 R over a 30-day hold and about
  0.07 R to 0.16 R over 5 to 7 days (spread included), against a spread alone of under 0.01 R.
- FundedNext bans bots and servers on accounts of $50,000 and up. A third-party copy says FundingPips bans
  servers; its own help pages refused our requests, so that is unchecked.
- FTMO 2-Step takes the daily loss from the midnight closed balance; Blue Guardian and BrightFunded use the
  higher of balance and equity, so an open multi-day profit raises the next day's loss line (check.md, row 3c;
  other firms only from third parties).
- FTMO Swing accounts bought from 17 Dec 2026 in "selected countries" have a 3% daily loss limit, not 5%
  (FTMO's trading-objectives page; a "Checked" line in `findings-method.md`).
- Public payout figures: only about 1% to 7% of buyers are ever paid (`findings-method.md`, from firm reports
  and press; not re-checked).

## Limits

Five of the firms in the agent's audit were re-checked for bonds; the others were not. The
financing percentages depend on the index level and contract size the agent assumed; the points per lot are
exact. Financing for a short is much smaller, and a swap-free add-on (BrightFunded, PipFarm) changes the sums.
Nothing here was traded.
