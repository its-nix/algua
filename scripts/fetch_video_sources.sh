#!/usr/bin/env bash
#
# Queue new YouTube transcripts for the futures idea loop. Runs on the operator Mac, because
# YouTube refuses the VPS's datacenter address. Daily via launchd
# (deploy/macos/com.algua.video-sources.plist).
#
# For each channel in deploy/futures/sources.yaml it lists the newest uploads. For each one the
# VPS has never seen, it makes a transcript with the Nix `watch` skill: captions, otherwise local
# Whisper. No cookies, sign-ins or workarounds. The transcript and its metadata are copied to the
# VPS, where `algua futures source-add` queues them once.
#
# Env: ALGUA_VPS_HOST (ssh alias, default vps), WATCH_SKILL (watch.py path),
#      ALGUA_VIDEO_MAX (videos transcribed per run, default 5).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${ALGUA_VPS_HOST:-vps}"
WATCH="${WATCH_SKILL:-$HOME/Projects/nix/kit/skills/watch/scripts/watch.py}"
MAX="${ALGUA_VIDEO_MAX:-5}"
IDEA_DIR=/home/algua/algua-data/futures-ideas
ALGUA=/home/algua/Projects/algua/.venv/bin/algua
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
log() { echo "$(date -u +%FT%TZ) video-sources: $*"; }
# Same id the VPS queue uses (algua/futures/idea_sources.py:_slug).
slug() { python3 -c 'import re,sys; print(re.sub(r"[^a-z0-9]+", "-", sys.argv[1].lower()).strip("-")[:80])' "youtube-$1"; }

[ -f "$WATCH" ] || { log "watch skill not found at $WATCH"; exit 1; }
SEEN="$(ssh -n "$HOST" "sudo -u algua cat $IDEA_DIR/sources/seen.txt 2>/dev/null || true")"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

done_count=0
while IFS='|' read -r venue url latest; do
  [ -n "$venue" ] || continue
  while read -r vid; do
    [ -n "$vid" ] || continue
    [ "$done_count" -lt "$MAX" ] || break 2
    grep -qx "$(slug "$vid")" <<<"$SEEN" && continue
    video="https://www.youtube.com/watch?v=$vid"
    out="$WORK/$vid"
    if ! python3 "$WATCH" "$video" --transcript-only --output-dir "$out" </dev/null >"$WORK/$vid.log" 2>&1; then
      log "no transcript for $video ($(tail -1 "$WORK/$vid.log"))"; continue
    fi
    bundle="$(dirname "$(find "$out" -name transcript.txt | head -1)")"
    [ -f "$bundle/transcript.txt" ] || { log "no transcript for $video"; continue; }
    remote="/tmp/algua-video-$vid"
    ssh -n "$HOST" "rm -rf $remote && mkdir -p $remote"
    scp -q "$bundle/transcript.txt" "$bundle/metadata.json" "$HOST:$remote/" </dev/null
    if ! ssh -n "$HOST" "chmod -R a+rX $remote && sudo -u algua env ALGUA_FUTURES_IDEA_DIR=$IDEA_DIR \
      $ALGUA futures source-add --bundle $remote --url '$video' --venue '$venue' \
      >/dev/null; rc=\$?; rm -rf $remote; exit \$rc"; then
      log "VPS refused $video"; continue
    fi
    log "queued $video ($venue)"
    done_count=$((done_count + 1))
  done < <(yt-dlp --flat-playlist --playlist-end "$latest" --print "%(id)s" "$url" 2>/dev/null)
done < <(cd "$REPO" && uv run --quiet python -I -c '
import sys, yaml
for s in (yaml.safe_load(open(sys.argv[1])) or {}).get("youtube") or []:
    print("|".join((s["key"], s["url"], str(s.get("latest", 10)))))
' deploy/futures/sources.yaml)
log "done: $done_count new transcripts queued"
