#!/usr/bin/env bash
# Daily operator-Mac source fetch for the futures idea loop (launchd: deploy/macos/). Each step runs
# even if the other fails: YouTube transcripts, then X posts via the grok CLI.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
rc=0
bash "$DIR/fetch_video_sources.sh" || rc=1
bash "$DIR/fetch_x_sources.sh" || rc=1
exit "$rc"
