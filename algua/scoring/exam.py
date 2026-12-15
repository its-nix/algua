"""The final exam's arithmetic. Pure: the caller brings the sealed results (only the judge can)."""

import numpy as np

EXAM_T = 3.0


def exam(research: tuple[int, float, float], sealed: np.ndarray) -> dict[str, float | bool]:
    """The final exam: positive sealed R, and t >= 3 over research and sealed sessions together.

    ``research`` is (sessions, sum, sum of squares) of the kept setting's daily R.
    """
    n, total, squares = research
    n, total = n + len(sealed), total + float(sealed.sum())
    squares += float((sealed**2).sum())
    variance = (squares - total**2 / n) / (n - 1)
    t = total / n / (variance / n) ** 0.5 if variance > 0 else float("-inf")
    return {"sealed_positive": bool(sealed.sum() > 0), "combined_t": t,
            "passed": bool(sealed.sum() > 0 and t >= EXAM_T)}
