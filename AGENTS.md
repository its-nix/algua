# AGENTS.md — operating guide for `algua`

Algua is a research and trading system whose goal is profitable, robust strategies in **any market
and any holding period**. Today it holds a futures research system (`algua/futures`), a cross-asset
research lab (`algua/lab`) and an attended, paper-only IBKR desk experiment. Nothing trades real
money. The frozen US-stock platform was deleted on 2026-12-14; its lessons survive as the rules
below.

Read these before changing anything:

- `docs/PRD.md`: product intent, the research mandate and the owner's authority.
- `docs/architecture.md`: what each package owns and where the rules are enforced.
- `docs/research/`: every test already run, including the failures. Check it (and
  `algua/lab/hypotheses`) before proposing a test, so the same idea is not tested twice.
- `docs/agent/story-delivery.md`: small runnable slices and proportional checks.
- `algua-kb/README.md`: read it before product work. It holds the venture charter, decisions and
  lessons. Futures idea cycles skip it and follow their brief.

## Rules

These are the protective rules kept from the old platform (owner decision, 2026-12-14). A change
that needs to weaken one is the owner's decision: stop and ask.

**Against fooling ourselves**

1. **No look-ahead.** A decision sees only data that existed at that moment and acts on the next
   bar, never the bar it was computed on. Loaders serve data up to the decision time only
   (`algua/futures/prices.py::read_decision_bars`, `algua/data/serve.py`).
2. **Data that cannot change silently.** Data snapshots are immutable and content-hashed
   (`algua/data/store`, `uv run algua data verify`), and results record the snapshot they used.
3. **A sealed exam, used once.** The sealed years (futures from 2024-11-26, lab from 2024-12-01)
   are read only by the blind judge (`algua/funnel/exam.py`, `algua-futures-judge.timer`). Research code never
   reads it, and a candidate gets one exam.
4. **Every attempt counts.** Every idea and variant goes into a trial ledger and the pass bar
   accounts for the number of attempts. One count covers every system (`algua/trials/ledger.py`,
   `uv run algua trials count`); the machine ledgers feed it (`algua/futures/idea_ledger.py`,
   `algua/lab/runner.py`), and a hand-run study adds its row to `algua/trials/ledger.csv` with its
   write-up.
5. **Identity is code plus settings.** A changed rule or setting is a new trial; old results are
   never overwritten.
6. **Only passing evidence promotes.** No agent or person moves a strategy forward by hand.
7. **Honesty checks in the scorer:** costs on by default, double-cost stress, a random-direction
   control, nearby-settings stability, and profit that survives removing its best days.

**Against losing money by mistake**

8. **Real money only with the owner's signature.** No agent places a live order, enables live
   trading or touches broker credentials. Owner approvals are SSH signatures verified by
   `algua/primitives/ssh_signature.py`.
9. **Risk controls only tighten.** An automatic layer may reduce exposure, never add a position or
   raise size. Kill switch and loss-limit halts stay.
10. **One code path from test to trade.** The strategy logic that was tested is exactly what runs
    on paper and live.
11. **Health is measured in exchange sessions, not clock time.**
12. **Research agents only supply ideas.** In the funnel, models answer questions with every tool
    switched off (`.opencode/scripts/run_agent.sh --mode funnel`); trusted code files their answers and
    runs an idea's code in a jail without network (`algua/funnel/jail.py`). They never edit the
    scorer, the data, the rules or the ledger. An idea's code is frozen at its first test.
13. **One research memory.** Ideas live in the owner's private Ideas sheet, scores in the funnel's
    ledger. Every batch's counts and lessons, and every other result, failures included, are
    written up under `docs/research/` with their evidence and limitations.

**Data and secrets.** Licensed market data (Databento files) never enters the repo, a prompt or
chat. API keys stay in the owner's Keychain or the VPS env files, never in the repo. Each data
purchase needs the owner's OK on the price. This repository is public, so private Drive links and
trade or account records stay out of it too.

**Where knowledge goes.** Test results go to `docs/research/` (rule 13); other venture knowledge
goes to `algua-kb/`. `algua-kb/` is also the log of what Algua learns: lessons drawn from results in
`algua-kb/lessons/`, outside research in `algua-kb/sources/`. Outside results cover years Algua
keeps sealed, so idea-writing agents must not read `algua-kb/`, and a test built from it says its
sealed years are no longer blind. This is a guard, not a guarantee: under bwrap the OpenCode seam
replaces `algua-kb/` with an empty folder, but git history stays readable and there is no wall with
the sandbox off. Nothing in research, scoring or trading reads `algua-kb/`, and no document there
can relax these rules. Company context (what Nix is, its current bet) lives in the private [company
knowledgebase](https://github.com/its-nix/knowledgebase/blob/main/START-HERE.md): do not copy it
here or write project research there.

## Commands

Every command prints JSON on stdout and exits non-zero on failure.

```bash
uv run algua version | doctor
uv run algua data inspect | verify             # immutable snapshots
uv run algua data import-mes-history ...       # import a local Databento MES file
uv run algua funnel --help                     # one idea: test, losses, fix, screen, submit, report
uv run algua futures --help                    # idea ledger, screen, desk smoke
uv run algua funnel exam-summary               # aggregate exam counts (never the records)
uv run algua funnel eda <idea> | --batch        # exploratory pages, training years (VPS)
uv run algua lab run | report | judge          # cross-asset research lab
uv run algua trials count                      # the single trial ledger (exits 1 if stale)
uv run algua study reproduce --raw-dir <root>  # past results on the shared data layer and scorer
```

## Checks

```bash
uv run pytest -q          # parallel; skips tests marked slow
uv run pytest -q -m ""    # everything
uv run ruff check . && uv run mypy algua scripts && uv run lint-imports
```

- Use focused checks for small changes (owner direction, 2026-11-04); run the full set for broad
  changes. Report what actually ran.
- `lint-imports` enforces the package layering (pure leaf packages; research code never imports
  the CLI; CLI command modules never import each other). Adding an exemption is a design decision:
  say why.
- `tests/test_module_size_ratchet.py` is a shrink-only size cap for modules of 300+ lines.
- A change to `algua/markets`, `algua/scoring` or `algua/studies` reruns
  `uv run algua study reproduce --raw-dir <root>` on the owner's data before merge (CI has no
  licensed data), and the PR says what it printed.
- The VPS auto-deploys `main` commits whose CI `gate` job passed (`deploy/scripts/algua-deploy.sh`),
  so `main` stays protected.
