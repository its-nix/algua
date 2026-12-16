# One funnel, parts 3a and 3b: the Ideas sheet, steps 1 to 3 and the link search

**Goal:** `algua funnel work` takes ideas from a pitch to the screen on the server, with one row per idea in a
private Google Sheet. Part 3b adds the unexpected-link search. Part 3c deletes the old idea engine
and moves its paper reader (`algua/futures/idea_sources.py`), which the funnel uses, out of `algua/futures`.
Spec: [one funnel](../specs/2026-12-15-one-funnel-design.md).

## Decisions

- **Models only answer questions.** Each call is one prompt in, one text out, with every tool switched off
  (`run_agent.sh --mode funnel`). The script writes the files. So a model cannot reach the ledger, the prices,
  Google or the network, and rule 12's wall has nothing to hold back.
- **Two models:** the writer (pitches, card, code, choice of fix, lesson) and the critic (picks, attack,
  code against card). The script refuses to run with the same model in both roles.
- **The script's own record is the truth.** One JSON file per idea next to the ledger. The sheet is the
  owner's view of it, plus an inbox: a row with a pitch and no id is taken in and starts at step 2.
- **Idea code runs in a jail** that starts empty: the system's programs, this package, the research panel (read-only)
  and the ledger. No network. An error it raises on real prices is reported by its type only. It runs on an invented panel first, so a typo is repaired before the code is frozen.
- **The case, checked by arithmetic, not by a model:** the card states stop, target and expected gain as shares
  of the average range; the script works out the cost and refuses less than 3 times, or fewer than 20 days.
- **An attack must name its kind and show it:** peeks at later data, needs data we do not hold, repeats an idea
  by name, cannot be traded by the desk's rules, or the card contradicts itself. Anything else does not count.
- **What writers see:** the pitches and lessons so far, and market facts from 2010 to 2018. Never a price, a late
  year or an exam result.
- **It stops** at the number of cards asked for, when no model answers, and never touches the judge.

## Tasks

1. `drive.py` and `google.py` (restored; merged first, in their own pull request), `sheet.py`: take in owner rows, write one row per idea, put the frozen copy in the folder.
2. `ask.py`: one question to the first model that answers; `funnel` agent without tools; "spending limit" counts as
   a model that is down.
3. `facts.py`: cost and movement per market, 2010 to 2018.
4. `work.py` and its prompts: the steps, resumable after a stop at any point.
5. Server: research panel, sign-in file, jail, one trial idea end to end, then the sheet's link to the owner.
6. Links (3b): `links.py`, the preregistered search on 2010 to 2018, and its trial row.
7. `scrambled.py`: the same search on scrambled days, and from it the 2019 to 2023 bar a link idea must reach.
8. Themes take turns (`themes.py`, `pitches.py`); limits that stop an unattended batch (`progress.py`).
