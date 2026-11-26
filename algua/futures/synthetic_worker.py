"""Fixed B5 smoke strategy. Standalone so B3 can mount this file alone."""

import json
import sys
from pathlib import Path


def fixture_reply(member: str, episode: str, contract: str, close_ticks: int) -> dict:
    side = 1 if member == "primary" else -1
    return {
        "version": 1,
        "episode": episode,
        "contract": contract,
        "side": "long" if side == 1 else "short",
        "entry_ticks": close_ticks,
        "stop_ticks": close_ticks - 16 * side,
        "target_ticks": close_ticks + 16 * side,
    }


if __name__ == "__main__":
    payload = (
        sys.stdin.buffer.read() if sys.argv[1:] == ["--stdin"] else Path("/input").read_bytes()
    )
    print(json.dumps(fixture_reply(**json.loads(payload))))
