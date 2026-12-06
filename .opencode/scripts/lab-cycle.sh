#!/usr/bin/env bash
#
# ONE CYCLE OF THE CONTINUOUS RESEARCH LAB (fired back-to-back by algua-lab.timer).
#
#   1. pick up harness changes from the research branch (merge; hypothesis files never collide);
#   2. an agent (run_agent.sh --mode lab, bwrap write wall, sealed store masked, no web tools)
#      writes NEW hypothesis files into a throwaway worktree, steered by a rotating focus and the
#      ledger summary;
#   3. this TRUSTED driver imports only brand-new, well-formed files, scores them with
#      `algua lab run` in a no-network, read-only jail that cannot see the sealed store, and commits the
#      files plus the cycle note and results to the local lab branch.
#
# Every scored variant lands in the ledger, so the deflated-Sharpe bar rises with every cycle: the
# loop cannot buy a survivor with volume. It never runs `algua lab judge`; survivors are flagged
# in $ALGUA_LAB_DIR/loop/survivors.json for independent review first.
#
# Env: ALGUA_LAB_DIR (data lake + ledger), ALGUA_LAB_HYPOTHESES (per cycle, default 6),
# ALGUA_LAB_AGENT_TIMEOUT (default 30m), ALGUA_LAB_WORKERS (default 2),
# ALGUA_LAB_UPSTREAM (branch to merge harness updates from, default roadmap/futures-20261126),
# ALGUA_LAB_BACKOFF_MIN (pause after a provider quota error, default 60).
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO" || exit 1
export ALGUA_LAB_DIR="${ALGUA_LAB_DIR:-$HOME/algua-data/lab}"
N="${ALGUA_LAB_HYPOTHESES:-6}"
AGENT_TIMEOUT="${ALGUA_LAB_AGENT_TIMEOUT:-30m}"
WORKERS="${ALGUA_LAB_WORKERS:-2}"
UPSTREAM="${ALGUA_LAB_UPSTREAM:-roadmap/futures-20261126}"
BACKOFF_MIN="${ALGUA_LAB_BACKOFF_MIN:-60}"
STATE="$ALGUA_LAB_DIR/loop"
mkdir -p "$STATE/logs"
log() { echo "lab: $*"; }

exec 9>"$STATE/lock"
flock -n 9 || { log "a cycle is already running"; exit 0; }
if [ -f "$STATE/backoff_until" ] && [ "$(date +%s)" -lt "$(cat "$STATE/backoff_until")" ]; then
  log "provider backoff until $(date -u -d "@$(cat "$STATE/backoff_until")" +%FT%TZ)"; exit 0
fi

# 1. Harness updates. A conflict leaves the local branch as it was; the cycle still runs.
if git fetch -q origin "$UPSTREAM" 2>/dev/null; then
  git -c user.name=algua-lab -c user.email=algua-lab@localhost merge -q --no-edit FETCH_HEAD \
    >/dev/null 2>&1 || { git merge --abort 2>/dev/null; log "upstream merge conflicted; skipped"; }
fi
uv sync --frozen -q || { log "uv sync failed"; exit 1; }
PY="$REPO/.venv/bin/python"
ALGUA="$REPO/.venv/bin/algua"

# A jail for executing agent-written code: read-only host, writable lake (for the ledger), the
# sealed store masked, no network (needs the AppArmor-approved bwrap first on PATH, as on the
# VPS: /usr/local/libexec/algua). Falls back to plain execution only where bwrap is missing.
jail() {
  if command -v bwrap >/dev/null 2>&1; then
    local mask=()
    [ -d "$ALGUA_LAB_DIR/raw/full" ] && mask=(--tmpfs "$ALGUA_LAB_DIR/raw/full")
    bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --bind "$ALGUA_LAB_DIR" "$ALGUA_LAB_DIR" \
      "${mask[@]}" --unshare-net --unshare-pid --new-session --die-with-parent \
      --setenv NUMBA_CACHE_DIR /tmp/numba "$@"
  else
    NUMBA_CACHE_DIR="${TMPDIR:-/tmp}/numba" "$@"
  fi
}

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
CYCLE=$(( $(cat "$STATE/cycle" 2>/dev/null || echo 0) + 1 ))
echo "$CYCLE" > "$STATE/cycle"
FOCI=(
  "combining independent slow edges that beat their placebo into one preregistered portfolio"
  "crypto funding, basis and order-flow mechanisms (daily or hourly)"
  "calendar, event and institutional-flow effects (month-end, holidays, auctions, expiries, index events)"
  "volatility risk premia and VIX term-structure timing"
  "cross-asset relative value and pairs with economic linkages"
  "macro and credit regime timing from the FRED panel (respect publication lags)"
  "hourly crypto intraday structure (time-of-day, session handoffs, funding-hour effects)"
  "low-turnover, cost-aware versions of fast signals the ledger shows beat their placebo before costs"
  "machine learning: simple, regularised forecasts refitted causally inside weights() (expanding or rolling fits only)"
  "overnight versus intraday return decomposition in ETFs"
  "risk-managed and drawdown-controlled versions of known premia"
  "your choice: the least-explored family x dataset cell in the ledger"
)
FOCUS="${FOCI[$(( (CYCLE - 1) % ${#FOCI[@]} ))]}"

RUN="$REPO/.runs/lab-$STAMP"
git worktree add -q --detach "$RUN" HEAD || exit 1
trap 'git -C "$REPO" worktree remove --force "$RUN" >/dev/null 2>&1' EXIT

# 2. The prompt: brief + driver-generated ledger summary.
"$PY" - "$REPO/.opencode/scripts/lab-prompt.md" "$RUN/.lab-prompt.md" "$N" "$FOCUS" <<'PY' || exit 1
import sys
from algua.lab.runner import report
tpl, out, n, focus = sys.argv[1:5]
r = report(top=10**6)
fmt = lambda v: "-" if v is None else f"{v:.2f}"
lines = [f"Total trials so far: {r['total_trials']}. Hypotheses: {r['hypotheses']}. "
         f"Survivors: {len(r['survivors'])}.", "", "Counts by family x dataset:"]
cells = {}
for s in r["top"]:
    cells[(s["family"], s["dataset"])] = cells.get((s["family"], s["dataset"]), 0) + 1
lines += [f"- {f} / {d}: {c}" for (f, d), c in sorted(cells.items())]
lines += ["", "Top 40 by train alpha t (train Sharpe, alpha t, validation Sharpe, placebo p, DSR, failed checks):"]
for s in r["top"][:40]:
    lines.append(f"- {s['id']} ({s['family']}/{s['dataset']}): {fmt(s['train_sharpe'])}, "
                 f"{fmt(s['train_alpha_t'])}, {fmt(s['validation_sharpe'])}, {fmt(s['placebo_p'])}, "
                 f"{fmt(s['dsr'])}, {', '.join(s['failed'][:3]) or 'none'}")
rest = [f"{s['id']}" for s in r["top"][40:]]
if rest:
    lines += ["", "All other tested ids (rejected): " + ", ".join(rest)]
text = open(tpl).read().replace("{{N}}", n).replace("{{FOCUS}}", focus)
open(out, "w").write(text.replace("{{LEDGER}}", "\n".join(lines)))
PY

# 3. The agent writes files in the worktree only.
export ALGUA_LAB_PY="$PY"
AGENT_LOG="$STATE/logs/agent-$STAMP.log"
"$REPO/.opencode/scripts/run_agent.sh" --mode lab --workdir "$RUN" \
  --prompt-file "$RUN/.lab-prompt.md" --timeout "$AGENT_TIMEOUT" --log "$AGENT_LOG" >/dev/null
rc=$?
if [ "$rc" -eq 3 ]; then
  echo $(( $(date +%s) + BACKOFF_MIN * 60 )) > "$STATE/backoff_until"
  log "provider unavailable (rc 3); backing off ${BACKOFF_MIN}m"; exit 0
fi
[ "$rc" -eq 2 ] && { log "seam usage error"; exit 1; }

# 4. Import only new, well-formed files (agent code runs in the jail even here).
IMPORT="$STATE/logs/import-$STAMP.json"
jail "$PY" - "$RUN" "$REPO" "$N" > "$IMPORT" <<'PY'
import importlib.util, json, re, subprocess, sys
from pathlib import Path
from algua.lab.data import DATASETS
run, repo, cap = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
dst = repo / "algua/lab/hypotheses"
accepted, rejected = [], {}
for f in sorted((run / "algua/lab/hypotheses").glob("*.py")):
    hid = f.stem
    if f.name == "__init__.py" or (dst / f.name).exists():
        continue
    why = None
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,60}", hid):
        why = "bad file name"
    elif len(accepted) >= cap:
        why = "over the per-cycle cap"
    else:
        try:
            spec = importlib.util.spec_from_file_location(f"labcheck_{hid}", f)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            meta = m.META
            assert meta.get("id") == hid, "META id differs from the file name"
            missing = [k for k in ("family", "dataset", "mechanism", "source", "params") if k not in meta]
            assert not missing, f"META lacks {missing}"
            assert meta["dataset"] in DATASETS, f"unknown dataset {meta['dataset']}"
            assert callable(getattr(m, "weights", None)), "no weights()"
            lint = subprocess.run([str(repo / ".venv/bin/ruff"), "check", "--quiet", "--no-cache", str(f)],
                                  cwd=run, capture_output=True, text=True)
            assert lint.returncode == 0, "ruff: " + lint.stdout.strip()[:160]
        except Exception as e:  # noqa: BLE001 - any failure rejects the file
            why = f"{type(e).__name__}: {e}"[:240]
    if why:
        rejected[hid] = why
    else:
        accepted.append(hid)
print(json.dumps({"accepted": accepted, "rejected": rejected}))
PY
mapfile -t NEW < <("$PY" -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["accepted"]))' "$IMPORT")
[ "${#NEW[@]}" -eq 1 ] && [ -z "${NEW[0]}" ] && NEW=()
for hid in "${NEW[@]}"; do cp "$RUN/algua/lab/hypotheses/$hid.py" "$REPO/algua/lab/hypotheses/"; done

# 5. Score (sealed store masked, read-only host, network off). Every variant is counted in the ledger.
# Scores every new or changed file, so hypotheses merged from upstream (manual campaigns) are
# scored here too: this ledger is the single trial count.
RESULTS="$STATE/logs/run-$STAMP.json"
jail "$ALGUA" lab run --workers "$WORKERS" > "$RESULTS" 2>"$STATE/logs/run-$STAMP.err"
"$ALGUA" lab report --top 10 > "$STATE/report.json" 2>/dev/null

# 6. Record: cycle note (agent's note + driver results), survivors flag, scoreboard line, commit.
NOTE="docs/research/lab-cycles/$STAMP.md"
mkdir -p "$(dirname "$NOTE")"
"$PY" - "$RUN/.lab-notes.md" "$IMPORT" "$RESULTS" "$STATE/report.json" "$NOTE" "$CYCLE" "$FOCUS" \
  "$rc" "$STATE" "$STAMP" <<'PY'
import json, sys
from pathlib import Path
notes, imp, res, rep, out, cycle, focus, rc, state, stamp = sys.argv[1:11]
load = lambda p: json.loads(Path(p).read_text()) if Path(p).exists() and Path(p).read_text().strip() else {}
imp, res, rep = load(imp), load(res), load(rep)
fmt = lambda v: "-" if v is None else f"{v:.2f}"
lines = [f"# Lab cycle {cycle} ({stamp})", "", f"Focus: {focus}. Agent exit code: {rc}.", ""]
if Path(notes).exists():
    lines += ["## Agent note", "", Path(notes).read_text().strip(), ""]
lines += ["## Driver results", ""]
rows = res.get("results", [])
if rows:
    lines += ["| Hypothesis | Dataset | Verdict | Train Sharpe | Alpha t | Validation Sharpe | Placebo p | DSR |",
              "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['dataset']} | {r['verdict']} | {fmt(r['train_sharpe'])} | "
              f"{fmt(r['train_alpha_t'])} | {fmt(r['validation_sharpe'])} | {fmt(r['placebo_p'])} | "
              f"{fmt(r['dsr'])} |" for r in rows]
else:
    lines.append("No new hypothesis was scored.")
for hid, why in (imp.get("rejected") or {}).items():
    lines.append(f"- Rejected at import: `{hid}`: {why}")
lines += ["", f"Ledger after this cycle: {rep.get('hypotheses')} hypotheses, "
          f"{rep.get('total_trials')} trials, {len(rep.get('survivors', []))} survivors."]
Path(out).write_text("\n".join(lines) + "\n")
Path(state, "survivors.json").write_text(json.dumps(rep.get("survivors", []), indent=1))
with open(Path(state, "cycles.jsonl"), "a") as fh:
    fh.write(json.dumps({"stamp": stamp, "cycle": int(cycle), "focus": focus, "agent_rc": int(rc),
                         "accepted": imp.get("accepted", []), "rejected": list((imp.get("rejected") or {})),
                         "scored": res.get("scored", 0), "total_trials": rep.get("total_trials"),
                         "hypotheses": rep.get("hypotheses"),
                         "survivors": [s["id"] for s in rep.get("survivors", [])]}) + "\n")
PY

git add "$NOTE"
for hid in "${NEW[@]}"; do git add "algua/lab/hypotheses/$hid.py"; done
SURV="$("$PY" -c 'import json,sys; print(len(json.load(open(sys.argv[1]))))' "$STATE/survivors.json")"
SCORED="$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1])).get("scored", 0))' "$RESULTS" 2>/dev/null || echo 0)"
git -c user.name=algua-lab -c user.email=algua-lab@localhost commit -q \
  -m "lab(cycle $CYCLE): ${#NEW[@]} new hypotheses, $SCORED scored, $SURV survivors" >/dev/null 2>&1 || true
find "$STATE/logs" -type f -mtime +14 -delete 2>/dev/null
log "cycle $CYCLE done: ${#NEW[@]} new, $SCORED scored, $SURV survivors (agent rc $rc)"
