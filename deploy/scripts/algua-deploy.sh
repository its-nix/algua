#!/usr/bin/env bash
# Pull-based continuous deployment for the research VPS (algua-deploy.service, as root).
#
# Moves the deployed checkout to the newest origin/main commit on which CI's `gate` job passed,
# then syncs dependencies as the service user, installs the units listed in
# deploy/systemd/vps-managed-units and rebuilds the dashboard when web/ changed. A failed sync
# returns the checkout to the previous commit. The research loops pick up the new code at their
# next cycle (the futures loop merges this checkout's HEAD). Trading code is not deployed here:
# paper/live releases keep their owner-reviewed artifact route (deploy/systemd/README.md).
#
# Trust boundary: whatever reaches main can install systemd units on this host, so main stays
# owner-merged.
set -euo pipefail

REPO="${ALGUA_DEPLOY_CHECKOUT:-/home/algua/Projects/algua}"
OWNER="${ALGUA_DEPLOY_USER:-algua}"
GH_REPO="${ALGUA_DEPLOY_GITHUB_REPO:-its-nix/algua}"
CHECK="${ALGUA_DEPLOY_CHECK:-gate}"
STATE="${ALGUA_DEPLOY_STATE:-/var/lib/algua-deploy}"
UNITS_DIR=/etc/systemd/system

log() { echo "algua-deploy: $*"; }
as_owner() { runuser -u "$OWNER" -- env HOME="/home/$OWNER" PATH="/home/$OWNER/.local/bin:/usr/local/bin:/usr/bin:/bin" "$@"; }
git_() { as_owner git -C "$REPO" "$@"; }

mkdir -p "$STATE"
exec 9>"$STATE/lock"
flock -n 9 || { log "another deploy is running"; exit 0; }

git_ fetch -q origin main
current="$(git_ rev-parse HEAD)"

# CI's state on one exact commit (CI runs on every push to main).
ci_state() {
  curl -fsS --max-time 30 -H "Accept: application/vnd.github+json" \
    "https://api.github.com/repos/$GH_REPO/commits/$1/check-runs?check_name=$CHECK" |
    python3 -c 'import json,sys
runs = json.load(sys.stdin)["check_runs"]
done = [r for r in runs if r["status"] == "completed"]
print("success" if any(r["conclusion"] == "success" for r in done) else (done[0]["conclusion"] if done else "pending"))'
}

# Deploy the newest main commit (first parent, newest first) whose CI passed. Looking only at the
# tip starved deploys whenever merges landed faster than CI finished. A red commit is never
# deployed; if nothing newer than HEAD is green and something is red, the unit fails visibly.
target="" red=""
for c in $(git_ rev-list --first-parent --max-count=10 "$current..origin/main"); do
  state="$(ci_state "$c" || true)"  # an unreachable API counts as pending, never as red
  case "${state:-pending}" in
    success) target="$c"; break ;;
    pending) log "CI pending on ${c:0:10}" ;;
    *) red="$c"; log "not deploying ${c:0:10}: CI failed" ;;
  esac
done
if [ -z "$target" ]; then
  [ -n "$red" ] && exit 1
  exit 0
fi

if [ -n "$(git_ status --porcelain --untracked-files=no)" ]; then
  log "deployed checkout has local changes; refusing"; exit 1
fi
changed="$(git_ diff --name-only "$current" "$target")"
git_ merge -q --ff-only "$target"

rollback() {
  log "deploy of ${target:0:10} failed; returning to ${current:0:10}"
  git_ reset -q --hard "$current"
  as_owner bash -c "cd '$REPO' && uv sync --frozen -q" || true
  exit 1
}
as_owner bash -c "cd '$REPO' && uv sync --frozen -q" || rollback
if grep -q '^web/' <<<"$changed"; then
  as_owner bash -c "cd '$REPO' && uv sync --project web --frozen -q" || rollback
  if grep -q '^web/frontend/' <<<"$changed"; then
    as_owner bash -c "cd '$REPO/web/frontend' && npm ci --silent && npm run build --silent" || rollback
  fi
  systemctl try-restart algua-web.service
fi

# Units this host takes from the repo verbatim. Others keep their host-specific drop-ins.
reload=0
timers=()
while read -r unit; do
  case "$unit" in ''|'#'*) continue ;; esac
  src="$REPO/deploy/systemd/$unit"
  [ -f "$src" ] || { log "managed unit $unit missing from the repo"; continue; }
  # Enable a timer only when this deploy first installs it: one an operator disabled stays off
  # (2026-12-10: a docs-only deploy restarted the paused idea worker).
  [ -e "$UNITS_DIR/$unit" ] || case "$unit" in *.timer) timers+=("$unit") ;; esac
  if ! cmp -s "$src" "$UNITS_DIR/$unit"; then
    install -m 0644 "$src" "$UNITS_DIR/$unit"; reload=1; log "installed $unit"
  fi
done < "$REPO/deploy/systemd/vps-managed-units"
[ "$reload" = 1 ] && systemctl daemon-reload
[ "${#timers[@]}" -gt 0 ] && systemctl enable --now "${timers[@]}" >/dev/null 2>&1

printf '{"at":"%s","from":"%s","to":"%s","files":%s}\n' "$(date -u +%FT%TZ)" "$current" "$target" \
  "$(wc -l <<<"$changed" | tr -d ' ')" >> "$STATE/deployed.jsonl"
log "deployed ${current:0:10} -> ${target:0:10}"
