"""F1: normalise, de-duplicate and age-filter news items. Pure functions."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, List, Sequence, Tuple

UTC = timezone.utc
HEADLINE_WINDOW = timedelta(hours=6)
MAX_AGE = timedelta(hours=18)


@dataclass
class NewsItem:
    source: str
    url: str
    headline: str
    excerpt: str
    published_at: datetime
    tickers: List[str] = field(default_factory=list)


def _dt(value) -> datetime:
    if isinstance(value, datetime):
        d = value
    else:
        s = str(value).strip()
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            d = parsedate_to_datetime(s)
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def parse_alpaca_news(raw: dict, source: str = "Alpaca News (Benzinga)") -> List[NewsItem]:
    out = []
    for n in raw.get("news", []):
        url, headline = n.get("url"), n.get("headline")
        if not url or not headline or not n.get("created_at"):
            continue  # R1 needs a permanent link and timestamp; skip anything without them
        out.append(NewsItem(source, url, headline.strip(), (n.get("summary") or "")[:1500],
                            _dt(n["created_at"]), [s.upper() for s in n.get("symbols", [])]))
    return out


def parse_feed_entries(entries: Sequence[dict], source: str) -> List[NewsItem]:
    out = []
    for e in entries:
        url, title = e.get("link"), e.get("title")
        ts = e.get("published") or e.get("updated")
        if not url or not title or not ts:
            continue
        try:
            when = _dt(ts)
        except Exception:
            continue
        out.append(NewsItem(source, url, title.strip(), re.sub(r"<[^>]+>", " ", e.get("summary", ""))[:1500], when, []))
    return out


def _norm(h: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", h.lower()).strip()


def dedupe(items: Sequence[NewsItem]) -> Tuple[List[NewsItem], List[NewsItem]]:
    """Earliest item per URL, and per near-identical headline within 6 hours, is the primary."""
    primaries: List[NewsItem] = []
    dups: List[NewsItem] = []
    seen_url: Dict[str, NewsItem] = {}
    by_headline: Dict[str, List[NewsItem]] = {}
    for it in sorted(items, key=lambda i: i.published_at):
        if it.url in seen_url:
            dups.append(it)
            continue
        key = _norm(it.headline)
        match = next((p for p in by_headline.get(key, []) if abs(it.published_at - p.published_at) <= HEADLINE_WINDOW), None)
        if match is not None:
            dups.append(it)
            seen_url[it.url] = match
            continue
        primaries.append(it)
        seen_url[it.url] = it
        by_headline.setdefault(key, []).append(it)
    return primaries, dups


def is_fresh(it: NewsItem, now: datetime) -> bool:
    return (now - it.published_at) <= MAX_AGE
