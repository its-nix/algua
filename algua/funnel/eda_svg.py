"""Inline SVG charts for the EDA pages: no script, no network, colours from the page's CSS.

Marks carry classes (``gain``, ``loss``, ``mark``, ``axis``, ``grid``) that the page styles for
light and dark, and a ``<title>`` that the browser shows on hover. Every chart has one y scale.
"""

from collections.abc import Sequence
from html import escape
from math import floor, log10

W = 640  # viewBox width; the page scales it to its column
LEFT, RIGHT, TOP, BOTTOM = 52, 12, 12, 28


def num(x: float | None, digits: int = 2, sign: bool = True) -> str:
    """A number for people: '-' when there is none, a sign on gains and losses."""
    if x is None:
        return "–"
    text = f"{x:+,.{digits}f}" if sign else f"{x:,.{digits}f}"
    return text.replace("-", "−")


def _ticks(lo: float, hi: float, count: int = 4) -> list[float]:
    if hi <= lo:
        return [lo]
    raw = (hi - lo) / count
    step = 10 ** floor(log10(raw))
    step *= next(m for m in (1, 2, 2.5, 5, 10) if m * step >= raw)
    first = floor(lo / step) * step
    return [round(first + k * step, 6) for k in range(count + 3) if lo <= first + k * step <= hi]


class _Frame:
    """A plot area with one y scale from ``lo`` to ``hi``."""

    def __init__(self, height: int, lo: float, hi: float, top: int = TOP, width: int = W) -> None:
        if hi <= lo:
            lo, hi = lo - 1, hi + 1
        self.height, self.lo, self.hi, self.top = height, lo, hi, top
        self.bottom, self.right = top + height, width - RIGHT
        self.width = width - LEFT - RIGHT

    def y(self, v: float) -> float:
        return self.bottom - (v - self.lo) / (self.hi - self.lo) * self.height

    def x(self, share: float) -> float:
        return LEFT + share * self.width

    def grid(self, unit: str = "") -> str:
        out = []
        for v in _ticks(self.lo, self.hi):
            y = self.y(v)
            zero = " zero" if v == 0 else ""
            out.append(f'<line class="grid{zero}" x1="{LEFT}" x2="{self.right}"'
                       f' y1="{y:.1f}" y2="{y:.1f}"/><text class="axis" x="{LEFT - 6}" '
                       f'y="{y + 4:.1f}" text-anchor="end">{escape(num(v, _digits(v), False))}'
                       f'{unit}</text>')
        return "".join(out)


def _digits(v: float) -> int:
    return 0 if float(v).is_integer() else 2 if abs(v) < 1 else 1


def _svg(height: int, body: str, label: str, width: int = W) -> str:
    return (f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}" '
            f'preserveAspectRatio="xMidYMid meet">{body}</svg>')


def growth(dates: Sequence[str], path: Sequence[float], fall: Sequence[float]) -> str:
    """Total R since the window's start (top) and its fall from the high (bottom)."""
    if not dates:
        return '<p class="empty">No sessions.</p>'
    top = _Frame(190, min(0.0, *path), max(0.0, *path))
    low = _Frame(80, min(-1.0, *fall), 0.0, top=top.bottom + 34)
    n = max(len(dates) - 1, 1)
    line = " ".join(f"{top.x(i / n):.1f},{top.y(v):.1f}" for i, v in enumerate(path))
    area = (f"{low.x(0):.1f},{low.y(0):.1f} "
            + " ".join(f"{low.x(i / n):.1f},{low.y(v):.1f}" for i, v in enumerate(fall))
            + f" {low.x(1):.1f},{low.y(0):.1f}")
    years = []
    every = 1 if int(dates[-1][:4]) - int(dates[0][:4]) < 8 else 2
    seen: set[str] = set()
    for i, d in enumerate(dates):
        if d[:4] not in seen and int(d[:4]) % every == 0:
            years.append(f'<text class="axis" x="{top.x(i / n):.1f}" y="{low.bottom + 18}" '
                         f'text-anchor="middle">{d[:4]}</text>')
        seen.add(d[:4])
    worst = min(range(len(fall)), key=lambda i: fall[i])
    body = (top.grid() + f'<polyline class="line" points="{line}"><title>Total R at '
            f'{escape(dates[-1])}: {num(path[-1])}</title></polyline>'
            + low.grid() + f'<polygon class="loss-area" points="{area}"><title>Deepest fall '
            f'{num(fall[worst])} R total, {escape(dates[worst])}</title></polygon>'
            + f'<text class="axis label" x="{LEFT}" y="{top.bottom + 24}">Fall from the high '
            f'(R total)</text>' + "".join(years))
    return _svg(low.bottom + 26, body, "Growth in R and drawdown over the window")


def bars(labels: Sequence[str], values: Sequence[float | None], notes: Sequence[str],
         height: int = 170, width: int = W, tone: str | None = None) -> str:
    """One bar per part from zero, blue up and orange down (or all ``tone``); ``notes`` go in
    each hover title."""
    shown = [v or 0.0 for v in values]
    if not shown:
        return '<p class="empty">No trades.</p>'
    f = _Frame(height, min(0.0, *shown), max(0.0, *shown), width=width)
    step = f.width / len(shown)
    gap = min(2.0, step * 0.2)
    out = [f.grid()]
    every = max(1, round(len(labels) / 14))
    for k, (label, v, note) in enumerate(zip(labels, shown, notes, strict=True)):
        x = LEFT + k * step + gap / 2
        y0, y1 = sorted((f.y(0), f.y(v)))
        kind = tone or ("gain" if v > 0 else "loss" if v < 0 else "none")
        out.append(f'<rect class="{kind}" x="{x:.1f}" y="{y0:.1f}" width="{step - gap:.1f}" '
                   f'height="{max(y1 - y0, 0.5):.1f}" rx="2"><title>{escape(label)}: '
                   f'{escape(note)}</title></rect>')
        if k % every == 0:
            out.append(f'<text class="axis" x="{x + (step - gap) / 2:.1f}" y="{f.bottom + 16}" '
                       f'text-anchor="middle">{escape(label)}</text>')
    return _svg(f.bottom + BOTTOM, "".join(out), "Bar chart", width)


def histogram(edges: Sequence[float], counts: Sequence[int], marker: float | None = None,
              signed: bool = True, unit: str = "R") -> str:
    """Counts per bin; ``signed`` colours bins by the side of zero; ``marker`` draws a line."""
    if not counts or not any(counts):
        return '<p class="empty">No trades.</p>'
    f = _Frame(150, 0, max(counts))
    lo, hi = edges[0], edges[-1]
    lo, hi = (min(lo, marker), max(hi, marker)) if marker is not None else (lo, hi)
    span = (hi - lo) or 1.0
    out = [f.grid()]
    for a, b, c in zip(edges, edges[1:], counts, strict=False):
        x0, x1 = f.x((a - lo) / span), f.x((b - lo) / span)
        kind = ("gain" if a >= 0 else "loss") if signed else "mark"
        out.append(f'<rect class="{kind}" x="{x0 + 1:.1f}" y="{f.y(c):.1f}" '
                   f'width="{max(x1 - x0 - 2, 0.5):.1f}" height="{f.bottom - f.y(c):.1f}" rx="1">'
                   f'<title>{num(a)} to {num(b)} {unit}: {c:,}</title></rect>')
    for v in _ticks(lo, hi, 6):
        out.append(f'<text class="axis" x="{f.x((v - lo) / span):.1f}" y="{f.bottom + 16}" '
                   f'text-anchor="middle">{escape(num(v, _digits(v), False))}</text>')
    if marker is not None:
        x = f.x((marker - lo) / span)
        out.append(f'<line class="marker" x1="{x:.1f}" x2="{x:.1f}" y1="{TOP}" y2="{f.bottom}">'
                   f'<title>The idea: {num(marker)} {unit}</title></line>')
        end = x > W * 0.8
        out.append(f'<text class="axis label" x="{x - 4 if end else x + 4:.1f}" y="{TOP + 10}" '
                   f'text-anchor="{"end" if end else "start"}">the idea</text>')
    return _svg(f.bottom + BOTTOM, "".join(out), "Histogram")


def scatter(points: Sequence[Sequence[float]], x_label: str, y_label: str) -> str:
    """``(x, y, result)`` points, blue for a winner and orange for a loser."""
    if not points:
        return '<p class="empty">No trades.</p>'
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    f = _Frame(200, min(0.0, *ys), max(1.0, *ys), top=TOP + 14)
    hi = max(1.0, *xs)
    out = [f.grid()]
    for x, y, r in points:
        kind = "gain" if r > 0 else "loss"
        out.append(f'<circle class="{kind} dot" cx="{f.x(x / hi):.1f}" cy="{f.y(y):.1f}" r="2.6">'
                   f'<title>{num(x, sign=False)} R against, {num(y, sign=False)} R for us, ended '
                   f'{num(r)} R</title></circle>')
    for v in _ticks(0, hi, 5):
        out.append(f'<text class="axis" x="{f.x(v / hi):.1f}" y="{f.bottom + 16}" '
                   f'text-anchor="middle">{escape(num(v, _digits(v), False))}</text>')
    out.append(f'<text class="axis label" x="{W - RIGHT}" y="{f.bottom + 26}" text-anchor="end">'
               f'{escape(x_label)}</text><text class="axis label" x="{LEFT}" y="{TOP + 2}">'
               f'{escape(y_label)}</text>')
    return _svg(f.bottom + BOTTOM + 8, "".join(out), "Scatter chart")
