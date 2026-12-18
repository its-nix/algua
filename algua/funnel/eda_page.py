"""The EDA pages: one self-contained HTML file per idea and one per batch, in the Algua brand.

Everything is inline: the Lato font and the wordmark from ``docs/brand`` (left out, with a system
font, when the files are missing), the CSS, and the SVG charts of ``eda_svg``. No script and no
request leaves the page. Light and dark follow the viewer's system. Pages are derived from
licensed data: they stay in the data folder, never the repo, a prompt or the Ideas sheet.
"""

import base64
from collections.abc import Sequence
from functools import cache
from html import escape
from pathlib import Path
from typing import Any

from algua.funnel import eda_svg as svg
from algua.funnel.eda import BIN, FLAGS
from algua.funnel.eda_svg import num

BRAND = Path(__file__).resolve().parents[2] / "docs" / "brand"
HALF = 420  # chart width in the two-column views, so text keeps its size
KEEP_OUT = ("Derived from licensed market data: keep this page out of the repo, every prompt and "
            "the Ideas sheet.")

CSS = """
:root{color-scheme:light;--bg:#fff;--panel:#fff;--ink:#0b0b0d;--soft:#5b6470;--line:#e3e8ee;
--mist:#eaf4fb;--action:#006ba6;--gain:#2f8fea;--loss:#d9603b;--pass:#1d7a3a;--fail:#b3261e;
--font:Lato,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
--mono:ui-monospace,SFMono-Regular,Menlo,monospace}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0b0b0d;--panel:#121316;
--ink:#f2f4f7;--soft:#a3acb8;--line:#262a31;--mist:#13202b;--action:#00a8ff;--gain:#0a93e8;
--loss:#e0603e;--pass:#4cc27a;--fail:#ff7a70}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 var(--font)}
main{max-width:1040px;margin:0 auto;padding:24px 16px 64px}
header{display:flex;flex-wrap:wrap;align-items:center;gap:12px 20px;
border-bottom:1px solid var(--line);padding-bottom:16px}
header img{width:120px;height:auto}.dark-logo{display:none}
@media (prefers-color-scheme:dark){.light-logo{display:none}.dark-logo{display:inline}}
h1{font-size:22px;margin:0;font-weight:700}h2{font-size:17px;margin:0 0 4px}
.sub,.how,.empty,.note{color:var(--soft);margin:0}.how{margin-bottom:10px}
.note{font-size:13px;margin-top:6px}code,td.n,.tile b{font-family:var(--mono)}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;
margin:18px 0}
.tile{background:var(--mist);border-radius:8px;padding:10px 12px}
.tile span{display:block;font-size:12px;color:var(--soft)}.tile b{font-size:20px}
.tile.lead b{color:var(--action)}
section{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;
margin:14px 0}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:14px}
.grid2 section{margin:0}
table{border-collapse:collapse;width:100%;font-size:13px;margin-top:8px}
th,td{padding:4px 8px;border-bottom:1px solid var(--line);text-align:left}
th{font-weight:700;color:var(--soft)}td.n,th.n{text-align:right}.scroll{overflow-x:auto}
.checks{list-style:none;padding:0;margin:8px 0 0;columns:2 260px}.checks li{break-inside:avoid}
.ok{color:var(--pass)}.bad{color:var(--fail)}.flags li{margin:4px 0}
svg{width:100%;height:auto;display:block;margin-top:6px}
svg text{font:11px var(--font);fill:var(--soft)}svg .label{fill:var(--ink)}
.grid{stroke:var(--line)}.grid.zero{stroke:var(--soft)}
.gain{fill:var(--gain)}.loss{fill:var(--loss)}.none,.mark{fill:var(--soft)}
.line{fill:none;stroke:var(--gain);stroke-width:2}.loss-area{fill:var(--loss);opacity:.55}
.marker{stroke:var(--ink);stroke-width:2;stroke-dasharray:4 3}.dot{opacity:.7}
.cell{border-radius:4px;text-align:right;font-family:var(--mono)}
.bar{height:10px;border-radius:2px;background:var(--loss);display:inline-block;vertical-align:middle}
a{color:var(--action)}
"""


@cache
def _assets() -> tuple[str, str]:
    """The embedded fonts and the wordmark, or nothing where the brand files are missing."""
    def data(path: Path, kind: str) -> str | None:
        return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}" \
            if path.exists() else None

    fonts = "".join(
        f"@font-face{{font-family:Lato;font-weight:{w};src:url({src}) format('truetype')}}"
        for w, name in ((400, "Regular"), (700, "Bold"))
        if (src := data(BRAND / "fonts" / f"Lato-{name}.ttf", "font/ttf")))
    logos = [data(BRAND / "exports" / f"logo-horizontal{s}.png", "image/png")
             for s in ("", "-reversed")]
    logo = "".join(f'<img class="{c}" src="{src}" alt="Algua">'
                   for c, src in zip(("light-logo", "dark-logo"), logos, strict=True) if src)
    return fonts, logo or "<b>Algua</b>"


def _page(title: str, sub: str, body: str) -> str:
    fonts, logo = _assets()
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
            f'<title>{escape(title)}</title><style>{fonts}{CSS}</style></head><body><main>'
            f'<header>{logo}<div><h1>{escape(title)}</h1><p class="sub">{escape(sub)}</p></div>'
            f'</header><p class="note">{KEEP_OUT}</p>{body}</main></body></html>')


def _tile(label: str, value: str, lead: bool = False) -> str:
    return (f'<div class="tile{" lead" if lead else ""}"><span>{escape(label)}</span>'
            f'<b>{escape(value)}</b></div>')


def _section(title: str, how: str, body: str) -> str:
    return f'<section><h2>{escape(title)}</h2><p class="how">{escape(how)}</p>{body}</section>'


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def _table(head: Sequence[str], rows: Sequence[Sequence[str]], numeric: range = range(1, 99)
           ) -> str:
    """Cells are HTML already; the columns in ``numeric`` align right."""
    th = "".join(f'<th{" class=n" if k in numeric else ""}>{escape(h)}</th>'
                 for k, h in enumerate(head))
    body = "".join("<tr>" + "".join(f'<td{" class=n" if k in numeric else ""}>{c}</td>'
                                    for k, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="scroll"><table><tr>{th}</tr>{body}</table></div>'


def _groups(rows: list[dict[str, Any]], label: str, width: int = svg.W, name: Any = str) -> str:
    """Bars of R per trade, then the table: per trade first, the total last."""
    names = [name(g["part"]) for g in rows]
    out = svg.bars(names, [g["r_per_trade"] for g in rows],
                   [f"{num(g['r_per_trade'])} R per trade, {g['trades']:,} trades, "
                    f"{num(g['r_total'], 1)} R total" for g in rows], 150, width)
    return out + _table(
        (label, "Trades", "R per trade", "Win rate", "Gross R per trade", "Cost R per trade",
         "R total"),
        [(escape(n), f"{g['trades']:,}", num(g["r_per_trade"]), _pct(g["win_rate"]),
          num(g["gross_r_per_trade"]), num(g["cost_r_per_trade"], sign=False),
          num(g["r_total"], 1)) for n, g in zip(names, rows, strict=True)])


def _checks(verdict: dict[str, Any] | None) -> str:
    if not verdict:
        return _section("Funnel checks", "No recorded test for this idea.", "")
    items = "".join(f'<li class="{"ok" if ok else "bad"}">{"✓ pass" if ok else "✗ fail"} · '
                    f'<code>{escape(k)}</code></li>' for k, ok in verdict["checks"].items())
    word = "passed" if verdict["passed"] else "failed"
    return _section(f"Funnel checks: the {verdict['step']} {word}",
                    "As recorded in the funnel's ledger; this page decides nothing.",
                    f'<ul class="checks">{items}</ul>')


def _flags(keys: Sequence[str]) -> str:
    if not keys:
        return _section("Patterns", "None of the known patterns shows.", "")
    return _section("Patterns worth a look", "Read the matching view below before believing one.",
                    '<ul class="flags">' + "".join(f"<li>{escape(FLAGS[k])}</li>" for k in keys)
                    + "</ul>")


def idea_page(about: dict[str, Any], v: dict[str, Any]) -> str:
    h, c = v["headline"], v["costs"]
    first, last = about["window"]
    tiles = "".join((
        _tile("R per trade (net)", num(h["mean_r"], 3), True),
        _tile("Payoff (avg win ÷ avg loss)", num(h["payoff"], sign=False)),
        _tile("Win rate", _pct(h["win_rate"])), _tile("Filled trades", f"{h['trades']:,}"),
        _tile("Cost per trade (R)", num(h["cost_r_per_trade"], 3, False)),
        _tile("R total over the window", num(h["r_total"], 1)),
        _tile("Deepest drawdown (R total)", num(h["max_drawdown_r"], 1, False)),
        _tile("Longest losing streak (trades)", str(h["longest_losing_streak"]))))
    g, ex, coin = v["growth"], v["excursions"], v["attacks"]["coin"]
    hist = v["histogram"]
    ended = v["outcomes"]
    unfilled = ", ".join(f"{k} {n:,}" for k, n in ended["unfilled"].items()) or "none"
    body = [f'<div class="tiles">{tiles}</div>', _checks(about.get("verdict")), _flags(v["flags"]),
            _section("Growth in R, with drawdown", "Summed daily net R, all markets at equal "
                     "risk (R total). Long flat or falling stretches matter more than the end.",
                     svg.growth(g["dates"], g["r_total"], g["drawdown_r"])),
            _section("R per trade", f"Net R of each filled trade, in {svg.num(BIN, sign=False)}R "
                     f"bins; {hist['below']:,} below and {hist['above']:,} above the range are in "
                     "the end bins. A 2R idea shows a pile near −1 and another at +2 or more.",
                     svg.histogram(hist["edges"], hist["counts"]))]
    body.append('<div class="grid2">' + "".join((
        _section("By year", "R per trade in each year.", _groups(v["by_year"], "Year", HALF)),
        _section("By entry hour (Chicago)", "Hour of the decision minute.",
                 _groups(v["by_hour"], "Hour", HALF, name=lambda x: f"{x:02d}")),
        _section("By weekday", "Of the session's end day.", _groups(v["by_weekday"], "Day", HALF)),
        _section("Long against short", "A long-only profit in a rising market can be drift.",
                 _groups(v["by_side"], "Side", HALF)),
        _section("Calm against wild days", "Wild: the last 20 sessions' range above its "
                 "one-year median.", _groups(v["by_day_kind"], "Days", HALF)),
        _section("By market", "Each market at equal risk.",
                 _groups(v["by_market"], "Market", HALF)),
    )) + "</div>")
    body.append(_section(
        "How trades ended", f"Filled trades by how they closed. Entries that never filled: "
        f"{escape(unfilled)}.", _groups(ended["filled"], "Ended")))
    body.append(_section(
        "Costs", f"Fees and slippage in R. The screen fails an idea over "
        f"{c['limit_r_per_trade']}R a trade.", _table(
            ("Measure", "Value"),
            [("Cost per trade (R)", num(c["cost_r_per_trade"], 3, False)),
             ("Gross R per trade", num(h["gross_r_per_trade"], 3)),
             ("Net R per trade", num(h["mean_r"], 3)),
             ("Gross R total", num(c["gross_r_total"], 1)),
             ("Net R total", num(c["net_r_total"], 1)),
             ("Cost R total (gross − net gap)", num(c["cost_r_total"], 1, False)),
             ("Costs as a share of gross profit", _pct(c["cost_share_of_gross"]))])))
    body.append(_section(
        "How far trades went against and for us", "Each dot a trade (up to 1,500): the furthest it "
        "went against us (across) and for us (up) before it closed, in R; blue won, orange lost. "
        f"{ex['losers_up_1r_first']:,} of {ex['losers']:,} losers were 1R up first; "
        f"{ex['winners_down_half_r_first']:,} of {ex['winners']:,} winners were 0.5R down first.",
        svg.scatter(ex["points"], "R against us", "R for us")))
    late = v["attacks"]["late"]
    body.append(_section(
        "Against a coin flip and a late entry", f"The idea's own trades with a fair coin for each "
        f"side, {coin['draws']:,} draws (R total over the window). The idea's net R beats "
        f"{_pct(coin['share_below_idea'])} of them; the screen needs more than the 95th "
        f"percentile ({num(coin['p95_r_total'], 1)} R).",
        svg.histogram(coin["histogram"]["edges"], coin["histogram"]["counts"],
                      coin["idea_r_total"], signed=False, unit="R total")
        + _table(("Trades", "R per trade", "R total"),
                 [("The idea", num(coin["idea_r_per_trade"], 3), num(coin["idea_r_total"], 1)),
                  ("Coin flip, median", num(coin["median_r_per_trade"], 3),
                   num(coin["median_r_total"], 1))]
                 + [(f"Decided {x['minutes']} min later{' (screen check)' if x['decides'] else ''}",
                     num(x["r_per_trade"], 3), num(x["r_total"], 1)) for x in late])))
    body.append(_section(*_nearby(v["nearby"])))
    s = v["streaks"]
    body.append(_section(
        "Losing streaks", f"Losing trades in a row, in the order they were decided. Longest: "
        f"{s['longest']}.", svg.bars([str(x["length"]) for x in s["by_length"]],
                                     [x["count"] for x in s["by_length"]],
                                     [f"{x['count']:,} streaks" for x in s["by_length"]], 120,
                                     tone="loss")))
    title = f"{about['idea']}: exploratory analysis"
    sub = (f"{first} to {last} (training years) · markets {', '.join(about['markets'])} · "
           f"settings {about['params']} · fixes {', '.join(about['fixes']) or 'none'}")
    return _page(title, sub, "".join(body))


def _nearby(n: dict[str, Any]) -> tuple[str, str, str]:
    title = "Nearby settings"
    if n.get("whole_training") is False or not n["scored"]:
        return (title, "Shown only for the whole training years, the window the screen scored "
                "them on." if n.get("whole_training") is False else "Not scored: the idea did not "
                "reach the screen, and scoring them here would add trials (rule 4).", "")
    top = max([abs(n["idea_r_total"])] + [abs(c["r_total"]) for r in n["rows"]
                                         for c in (r["lower"], r["higher"]) if c and
                                         c["r_total"] is not None]) or 1.0

    def cell(r_total: float | None, label: str) -> str:
        if r_total is None:
            return f'<span class="note">{escape(label)}</span>'
        tone = "--gain" if r_total > 0 else "--loss"
        share = round(60 * abs(r_total) / top)
        return (f'<div class="cell" style="background:color-mix(in srgb,var({tone}) {share}%,'
                f'transparent);padding:2px 6px">{num(r_total, 1)}</div>')

    def side(c: dict[str, Any] | None) -> str:
        if c is None:
            return "–"
        missing = "under 2R, left out" if c["under_2r"] else "not recorded"
        return f'<code>{c["value"]}</code> {cell(c["r_total"], missing)}'

    rows = [(f'<code>{escape(r["param"])}</code>', side(r["lower"]),
             f'<code>{r["base"]}</code> {cell(n["idea_r_total"], "")}', side(r["higher"]))
            for r in n["rows"]]
    return (title, "Two thirds and three halves of each setting, as the screen scored them (R "
            "total over the training years; only totals are recorded).",
            _table(("Setting", "Two thirds", "The idea", "Three halves"), rows))


def batch_page(counts: dict[str, int], rows: list[dict[str, Any]], failed: dict[str, int],
               flagged: dict[str, int], made: str) -> str:
    """Where a batch of ideas fails: its checks, its patterns, and one row per idea."""
    tiles = "".join(_tile(k.replace("_", " ").capitalize(), f"{v:,}", k == "ideas")
                    for k, v in counts.items())

    def bars(found: dict[str, int], name: Any) -> str:
        top = max(found.values(), default=0) or 1
        return _table(("", "Ideas", ""), [
            (name(k), f"{n:,}", f'<span class="bar" style="width:{round(160 * n / top)}px"></span>')
            for k, n in sorted(found.items(), key=lambda x: -x[1])])

    table = _table(
        ("Idea", "Stopped at", "Trades", "R per trade", "Payoff", "Win rate", "Cost R per trade",
         "Long R per trade", "Short R per trade", "Best hour's share of gains", "Failed checks",
         "Patterns"),
        [(f'<a href="{escape(r["idea"])}.html">{escape(r["idea"])}</a>' if r["page"]
          else escape(r["idea"]), escape(r["stage"]), f"{r['trades']:,}" if r["trades"] else "–",
          num(r["mean_r"], 3), num(r["payoff"], sign=False), _pct(r["win_rate"]),
          num(r["cost_r_per_trade"], 3, False), num(r["long_r_per_trade"], 3),
          num(r["short_r_per_trade"], 3), _pct(r["best_hour_share"]),
          escape(", ".join(r["failed"])) or "–", escape(", ".join(r["flags"])) or "–")
         for r in rows], numeric=range(2, 10))
    body = (f'<div class="tiles">{tiles}</div>'
            + _section("Where ideas fail", "Ideas that failed each check, as the ledger recorded "
                       "it. An idea under the screen's bar fails only t_at_bar there.",
                       bars(failed, lambda k: f"<code>{escape(k)}</code>"))
            + _section("Patterns across ideas", "Ideas that show each pattern on the training "
                       "years.", bars(flagged, lambda k: escape(FLAGS[k])))
            + _section("Every idea", "R per trade leads; open an idea for its views. Rows sorted "
                       "by R per trade.", table))
    return _page("Funnel batch: exploratory summary", made, body)
