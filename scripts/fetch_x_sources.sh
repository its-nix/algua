#!/usr/bin/env bash
#
# Queue systematic trading rules posted on X for the futures idea loop. Runs on the operator Mac,
# where the official `grok` CLI is signed in with the owner's SuperGrok subscription; its search
# tool reads X posts directly. Grok runs headless with ONE tool allowed, web_search (which covers X):
# no shell, file, edit or page-fetch tools. A headless run cannot approve them anyway; without the
# allowlist it tries to and ends with no answer.
#
# For each `x` entry in deploy/futures/sources.yaml, Grok returns up to `max` posts from the last
# `days` days. Each post must state a testable rule: an entry, an exit and a time or indicator
# condition, never a one-day plan with fixed price levels. Each new post is queued on the VPS once,
# as id x-<status id>. Grok's output is untrusted: posts without a well-formed x.com status URL are
# dropped.
#
# Env: ALGUA_VPS_HOST (ssh alias, default vps), GROK_BIN (default ~/.grok/bin/grok).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${ALGUA_VPS_HOST:-vps}"
GROK="${GROK_BIN:-$HOME/.grok/bin/grok}"
# The funnel's reading folder: its `reading` theme takes one item per draw (algua/cli/funnel_cmd.py).
QUEUE=/home/algua/algua-data/funnel/work/reading
ALGUA=/home/algua/Projects/algua/.venv/bin/algua
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
log() { echo "$(date -u +%FT%TZ) x-sources: $*"; }

[ -x "$GROK" ] || { log "grok CLI not found at $GROK"; exit 1; }
SEEN="$(ssh -n "$HOST" "sudo -u algua cat $QUEUE/seen.txt 2>/dev/null || true")"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

queued=0
while IFS='|' read -r venue topic days max; do
  [ -n "$venue" ] || continue
  prompt="Search X posts from the last $days days for $topic. Keep only posts that state a \
SYSTEMATIC, backtestable rule: a precise entry condition, a precise exit (stop, target or time) and \
the time window or indicator it uses. Exclude one-day trade plans built on fixed price levels, \
signals services, recaps and opinions. Use only your search tool: do not fetch pages or run code, \
and write the answer directly from the search results. Return at most $max posts as one JSON object in a \
\`\`\`json fenced block: {\"items\": [{\"url\": \"https://x.com/<handle>/status/<id>\", \"author\": \
\"@handle\", \"date\": \"YYYY-MM-DD\", \"text\": \"the post's own words, up to 600 characters\", \
\"rule\": \"the rule restated in one line\"}]}. Return {\"items\": []} if none qualify."
  mkdir -p "$WORK/run" && rm -rf "$WORK/run/"*
  if ! (cd "$WORK/run" && "$GROK" -p "$prompt" --max-turns 10 \
        --tools web_search </dev/null >"$WORK/out.txt" 2>"$WORK/err.txt"); then
    log "grok failed for $venue: $(tail -1 "$WORK/err.txt")"; continue
  fi
  python3 - "$WORK/out.txt" "$WORK/items" "$venue" >"$WORK/kept.txt" <<'PY' || { log "unparseable output for $venue"; continue; }
import json, re, sys
from pathlib import Path
out, items_dir, venue = sys.argv[1:4]
text = Path(out).read_text()
blocks = re.findall(r"```json\s*(\{.*?\})\s*```", text, re.S)
items = json.loads(blocks[-1])["items"] if blocks else []
Path(items_dir).mkdir(exist_ok=True)
for item in items:
    url = str(item.get("url", ""))
    m = re.fullmatch(r"https://(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/(\d{5,25})", url)
    rule = str(item.get("rule", "")).strip()
    if not m or not rule:
        continue
    handle, status = m.groups()
    date = str(item.get("date", ""))[:10]
    date = date if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) else "unknown"
    body = (f"Post by @{handle} on X, {date}: {url}\n\nPost text (as quoted by Grok's X search; "
            f"verify at the URL):\n{str(item.get('text', ''))[:600]}\n\nRule as restated by Grok: "
            f"{rule[:400]}\n")
    Path(items_dir, f"{status}.txt").write_text(body)
    Path(items_dir, f"{status}.meta").write_text(f"{handle}|{date}|https://x.com/{handle}/status/{status}\n")
print(f"{len(blocks)} json blocks, {len(items)} posts returned, "
      f"{len(list(Path(items_dir).glob('*.meta')))} with a valid x.com status URL")
PY
  log "$venue: $(cat "$WORK/kept.txt")"
  for meta in "$WORK/items"/*.meta; do
    [ -e "$meta" ] || continue
    status="$(basename "$meta" .meta)"
    IFS='|' read -r handle date url <"$meta"
    grep -qx "x-$status" <<<"$SEEN" && continue
    remote="/tmp/algua-x-$status.txt"
    scp -q "$WORK/items/$status.txt" "$HOST:$remote" </dev/null
    if ! ssh -n "$HOST" "chmod a+r $remote && sudo -u algua \
      $ALGUA futures source-add --dir $QUEUE --kind x --venue '$venue' --id 'x-$status' --url '$url' \
      --title '@$handle $date' --text-file $remote >/dev/null; rc=\$?; rm -f $remote; exit \$rc"; then
      log "VPS refused $url"; continue
    fi
    log "queued $url ($venue)"
    queued=$((queued + 1))
  done
  rm -rf "$WORK/items"
done < <(cd "$REPO" && uv run --quiet python -I -c '
import sys, yaml
for s in (yaml.safe_load(open(sys.argv[1])) or {}).get("x") or []:
    print("|".join((s["key"], s["topic"], str(s.get("days", 14)), str(s.get("max", 5)))))
' deploy/futures/sources.yaml)
log "done: $queued new posts queued"
