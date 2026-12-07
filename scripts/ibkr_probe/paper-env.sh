#!/bin/sh
# Run from the repository root. Resolve the entire CLI and decoder together.
set -eu
if [ "$#" -eq 0 ]; then
    echo 'usage: scripts/ibkr_probe/paper-env.sh COMMAND [ARGS...]' >&2
    exit 2
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
requirements=$work/requirements.txt
uv export --locked --no-emit-package tzdata > "$requirements"
cat >> "$requirements" <<'PINS'
ib_async==2.1.0
aeventkit==2.1.0
nest_asyncio==1.6.0
tzdata==2025.3
PINS

# ZoneInfo normally consults host TZif files before its installed tzdata fallback.
# Use the application's locked IANA files for exchange dates and decoded timestamps.
uv venv --python 3.12 "$work/venv"
uv export --locked --no-emit-project > "$work/stock.txt"
uv pip install --quiet --python "$work/venv" --target "$work/iana" -c "$work/stock.txt" tzdata
PYTHONTZPATH=$work/iana/tzdata/zoneinfo
export PYTHONTZPATH
uv pip install --quiet --python "$work/venv" -r "$requirements"
uv pip check --python "$work/venv" >&2
VIRTUAL_ENV=$work/venv
PATH=$VIRTUAL_ENV/bin:$PATH
export VIRTUAL_ENV PATH
"$@"
