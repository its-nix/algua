#!/usr/bin/env bash
# On a push, find a successful pull request run of the given workflow that tested exactly these
# files. A squash merge normally gives main the same file tree the pull request run checked out,
# and that run leaves an artifact named after the tree. Writes `tree` and, when found, `run` to
# GITHUB_OUTPUT. Any doubt (no marker, API error, fork, other workflow) leaves `run` empty, and
# the caller then runs everything.
# Usage: tested-tree.sh <workflow file name>
set -euo pipefail

tree=$(git rev-parse 'HEAD^{tree}')
echo "tree=$tree" >> "$GITHUB_OUTPUT"
[ "$GITHUB_EVENT_NAME" = push ] || exit 0

api() { gh api "repos/$GITHUB_REPOSITORY/actions/$1" --jq "$2" || true; }

runs=$(api "artifacts?name=tested-tree-$tree" '.artifacts[] | select(.expired == false)
  | .workflow_run | select(.head_repository_id == .repository_id) | .id')
for run in $runs; do
  [[ "$run" =~ ^[0-9]+$ ]] || continue
  passed=$(api "runs/$run" "select(.path == \".github/workflows/$1\" and .event == \"pull_request\"
    and .conclusion == \"success\") | .id")
  if [ "$passed" = "$run" ]; then
    echo "run=$run" >> "$GITHUB_OUTPUT"
    echo "::notice::Pull request run $run already passed on these exact files (tree $tree)."
    exit 0
  fi
done
echo "No pull request run passed on tree $tree. Running everything."
