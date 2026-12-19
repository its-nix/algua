#!/usr/bin/env bash
# Operator-Mac source fetch for the funnel's reading theme, every 4 days, run by the survey task
# (docs/agent/survey-run.md). Each step runs even if the other fails: YouTube transcripts, then X
# posts via the grok CLI.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
rc=0
bash "$DIR/fetch_video_sources.sh" || rc=1
bash "$DIR/fetch_x_sources.sh" || rc=1
exit "$rc"
