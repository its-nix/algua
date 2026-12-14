"""The daily panel the 2026-12-08 trend test was scored on, rebuilt on the shared layer.

The trend result (``docs/research/2026-12-08-futures-trend-preregistration.md``) came from the
lab's scorer on this panel. Until that scorer moves to ``algua.scoring``, the reproduction is
that the panel's content hash is unchanged: same input, same lab scorer, same result.
"""

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from algua.markets import daily

ROOTS = ("ES", "GC", "CL", "NG", "6E", "6J", "ZN", "HG")


LAB_FIELDS = ("open", "high", "low", "close", "volume", "roll")  # what the lab stored


def content_hash(frames: dict[str, pd.DataFrame]) -> str:
    """SHA-256 of the panel as the lab stores it: ``field|market`` columns, sorted, as floats."""
    wide = pd.concat({k: frames[k].astype(float) for k in LAB_FIELDS}, axis=1)
    wide.columns = [f"{f}|{m}" for f, m in wide.columns]
    wide = wide[sorted(wide.columns)]
    h = hashlib.sha256()
    h.update(",".join(wide.columns).encode())
    h.update(wide.index.asi8.tobytes())
    h.update(np.ascontiguousarray(wide.to_numpy(float)).tobytes())
    return h.hexdigest()


def platform_tag() -> str:
    """The libraries and platform a content hash holds for (float bytes and ns timestamps)."""
    import platform

    import pyarrow

    return (f"pandas {pd.__version__}, numpy {np.__version__}, pyarrow {pyarrow.__version__}, "
            f"{platform.system()} {platform.machine()}")


def run(raw: Path, cache: Path | None = None) -> dict[str, Any]:
    frames, prints = daily.panel(raw, ROOTS, cache=cache)
    close = frames["close"]
    return {"evidence": "data_reproduction", "sealed": "not read",
            "results": {"sessions": len(close), "first": str(close.index[0].date()),
                        "last": str(close.index[-1].date()),
                        "close_sum": {m: round(float(close[m].sum()), 2) for m in ROOTS},
                        "rolls": {m: int(frames["roll"][m].sum()) for m in ROOTS},
                        "volume": {m: int(frames["volume"][m].sum()) for m in ROOTS},
                        "content_hash": content_hash(frames), "platform": platform_tag()},
            "data": prints}
