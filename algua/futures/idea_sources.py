"""Outside sources for the futures idea loop: papers and videos, queued as untrusted text.

The owner steers ``deploy/futures/sources.yaml``. Trusted fetchers (no model) add one JSON
document per item to ``$ALGUA_FUTURES_IDEA_DIR/sources/queue/``:

- **arXiv** papers, fetched on the VPS from the public export API. Each gets its full text from the
  arXiv HTML rendering when one exists, otherwise its abstract.
- **YouTube** transcripts, made on the operator Mac by the Nix ``watch`` skill
  (``scripts/fetch_video_sources.sh``), because YouTube refuses the VPS's datacenter address.

Each cycle the driver takes one document (``take``), rotating source kinds equally (PRD §13), and
puts it in the prompt as data. The document moves to ``used/`` with the cycle stamp, so every idea
written from it can be traced to its source. A document's id is never queued twice.
"""

import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen

import yaml

MAX_CHARS = 40_000  # text kept per document: a long paper or a ~1 hour video
_ATOM = {"a": "http://www.w3.org/2005/Atom"}
ARXIV_PAGE = 50  # results per export-API call
ARXIV_DEPTH = 300  # deepest result read per query; a query may set its own `depth`
_AGENT = {"User-Agent": "algua-research/1.0 (futures idea sources)"}


def root() -> Path:
    base = os.environ.get("ALGUA_FUTURES_IDEA_DIR") or str(
        Path(os.environ.get("ALGUA_DATA_DIR", "data")) / "idea-ledger")
    return Path(base) / "sources"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]


def _seen(base: Path) -> set[str]:
    path = base / "seen.txt"
    return set(path.read_text().split()) if path.exists() else set()


def add(base: Path, *, kind: str, venue: str, doc_id: str, url: str, title: str,
        published: str | None, text: str) -> bool:
    """Queue one document unless its id was ever queued. Returns whether it was added."""
    slug = _slug(doc_id)
    if not slug or slug in _seen(base) or not text.strip():
        return False
    (base / "queue").mkdir(parents=True, exist_ok=True)
    doc = {"id": slug, "kind": kind, "venue": venue, "url": url, "title": title.strip(),
           "published": published, "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
           "text": text.strip()[:MAX_CHARS]}
    (base / "queue" / f"{slug}.json").write_text(json.dumps(doc, indent=1))
    with open(base / "seen.txt", "a") as fh:
        fh.write(slug + "\n")
    return True


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        self._skip += tag in ("script", "style", "nav", "header", "footer")

    def handle_endtag(self, tag: str) -> None:
        self._skip -= tag in ("script", "style", "nav", "header", "footer") and self._skip > 0

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def _get(url: str, timeout: int = 60) -> str:
    with urlopen(Request(url, headers=_AGENT), timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def _arxiv_text(arxiv_id: str, abstract: str) -> str:
    try:
        parser = _Text()
        parser.feed(_get(f"https://arxiv.org/html/{arxiv_id}"))
        body = " ".join(parser.parts)
        return body if len(body) > 2 * len(abstract) else abstract
    except Exception:  # no HTML rendering (older or TeX-failed papers): the abstract will do
        return abstract


def _arxiv_page(src: dict, start: int) -> list[ET.Element]:
    url = ("https://export.arxiv.org/api/query?search_query=" + quote(src["query"])
           + f"&sortBy={src.get('sort', 'relevance')}&sortOrder=descending"
           + f"&start={start}&max_results={ARXIV_PAGE}")
    return ET.fromstring(_get(url)).findall("a:entry", _ATOM)


def fetch_arxiv(base: Path, sources: dict, pause: float = 3.0) -> dict[str, int]:
    """Queue up to ``latest`` unseen papers per configured arXiv query.

    Pages past the first ``ARXIV_PAGE`` results (to ``depth``, default ``ARXIV_DEPTH``) once the
    top ones are all seen, so a query keeps feeding the loop instead of drying up after a few
    fetches. ``pause`` seconds separate API calls, as arXiv asks.
    """
    added: dict[str, int] = {}
    calls = 0
    for src in sources.get("arxiv") or []:
        latest, depth = int(src.get("latest", 5)), int(src.get("depth", ARXIV_DEPTH))
        count = 0
        for start in range(0, depth, ARXIV_PAGE):
            if count >= latest:
                break
            if calls:
                time.sleep(pause)
            calls += 1
            entries = _arxiv_page(src, start)
            for entry in entries:
                if count >= latest:
                    break
                arxiv_id = (entry.findtext("a:id", "", _ATOM).rsplit("/abs/", 1)[-1]).split("v")[0]
                if not arxiv_id or _slug(f"arxiv-{arxiv_id}") in _seen(base):
                    continue
                abstract = " ".join(entry.findtext("a:summary", "", _ATOM).split())
                count += add(base, kind="paper", venue=src["key"], doc_id=f"arxiv-{arxiv_id}",
                             url=f"https://arxiv.org/abs/{arxiv_id}",
                             title=" ".join(entry.findtext("a:title", "", _ATOM).split()),
                             published=entry.findtext("a:published", "", _ATOM)[:10] or None,
                             text=_arxiv_text(arxiv_id, abstract))
            if len(entries) < ARXIV_PAGE:  # the query has no more results
                break
        added[src["key"]] = count
    return added


def add_video(base: Path, bundle: Path, url: str, venue: str) -> bool:
    """Queue one transcript bundle written by the Nix ``watch`` skill."""
    meta = json.loads((bundle / "metadata.json").read_text())
    video_id = url.rsplit("v=", 1)[-1]
    published = meta.get("upload_date")
    if published and len(published) == 8:
        published = f"{published[:4]}-{published[4:6]}-{published[6:]}"
    return add(base, kind="video", venue=venue, doc_id=f"youtube-{video_id}", url=url,
               title=meta.get("title") or video_id, published=published,
               text=(bundle / "transcript.txt").read_text())


def take(base: Path, stamp: str) -> dict | None:
    """Next document, rotating kinds by how often each was used; oldest first within a kind."""
    queue = sorted((base / "queue").glob("*.json")) if (base / "queue").exists() else []
    if not queue:
        return None
    docs = [json.loads(p.read_text()) for p in queue]
    used: dict[str, int] = {}
    for p in (base / "used").glob("*.json") if (base / "used").exists() else []:
        kind = json.loads(p.read_text()).get("kind", "")
        used[kind] = used.get(kind, 0) + 1
    doc = min(docs, key=lambda d: (used.get(d["kind"], 0), d["fetched_at"], d["id"]))
    (base / "used").mkdir(parents=True, exist_ok=True)
    doc["used_by_cycle"] = stamp
    (base / "used" / f"{doc['id']}.json").write_text(json.dumps(doc, indent=1))
    (base / "queue" / f"{doc['id']}.json").unlink()
    return doc


def untake(base: Path, doc_id: str) -> None:
    """Return a document to the queue when no model could run its cycle."""
    used = base / "used" / f"{doc_id}.json"
    if used.exists():
        doc = json.loads(used.read_text())
        doc.pop("used_by_cycle", None)
        (base / "queue" / f"{doc_id}.json").write_text(json.dumps(doc, indent=1))
        used.unlink()


def load_sources(path: Path) -> dict:
    return yaml.safe_load(path.read_text()) or {}


def status(base: Path) -> dict[str, Any]:
    count = lambda d: len(list((base / d).glob("*.json"))) if (base / d).exists() else 0  # noqa: E731
    return {"queued": count("queue"), "used": count("used"), "seen": len(_seen(base))}
