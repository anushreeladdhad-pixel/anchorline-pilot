"""F1 network fetchers. Each returns normalised NewsItems; failures raise and are handled by the caller
(degraded mode: no new entries, exits keep running)."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List

import feedparser
import httpx

from ingest.normalize import NewsItem, parse_alpaca_news, parse_feed_entries, _dt

log = logging.getLogger(__name__)
UTC = timezone.utc

ALPACA_NEWS = "https://data.alpaca.markets/v1beta1/news"
EDGAR_ATOM = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=%s&company=&dateb=&owner=include&start=0&count=40&output=atom"
EDGAR_FORMS = ["8-K", "6-K", "424B", "SC 13D"]   # Form 4 is far too noisy to triage every minute; see DECISIONS.md
CIK_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
WIRES = {
    "GlobeNewswire": "https://www.globenewswire.com/RssFeed/orgclass/1/feedTitle/GlobeNewswire%20-%20News%20about%20Public%20Companies",
    "PR Newswire": "https://www.prnewswire.com/rss/news-releases-list.rss",
}
_cik_cache: Dict[int, str] = {}


def fetch_alpaca_news(key: str, secret: str, since: datetime, limit: int = 50) -> List[NewsItem]:
    r = httpx.get(ALPACA_NEWS, headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
                  params={"start": since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "limit": limit, "sort": "desc",
                          "include_content": "false"}, timeout=20)
    r.raise_for_status()
    return parse_alpaca_news(r.json())


def _cik_to_ticker(user_agent: str) -> Dict[int, str]:
    if not _cik_cache:
        r = httpx.get(CIK_MAP_URL, headers={"User-Agent": user_agent}, timeout=30)
        r.raise_for_status()
        for row in r.json().values():
            _cik_cache[int(row["cik_str"])] = row["ticker"].upper()
    return _cik_cache


def fetch_edgar(user_agent: str) -> List[NewsItem]:
    if not user_agent:
        log.warning("SEC_USER_AGENT not set: skipping EDGAR (SEC requires a contact User-Agent)")
        return []
    ciks = _cik_to_ticker(user_agent)
    out: List[NewsItem] = []
    for form in EDGAR_FORMS:
        r = httpx.get(EDGAR_ATOM % form.replace(" ", "+"), headers={"User-Agent": user_agent}, timeout=30)
        r.raise_for_status()
        for e in feedparser.parse(r.text).entries:
            m = re.search(r"\((\d{10})\)", e.get("title", "")) or re.search(r"CIK[=:]?\s*(\d+)", e.get("link", ""))
            ticker = ciks.get(int(m.group(1))) if m else None
            when = e.get("updated") or e.get("published")
            if not (e.get("link") and when and ticker):
                continue   # only filings we can map to a listed ticker
            out.append(NewsItem("SEC EDGAR", e["link"], e["title"].strip(),
                                re.sub(r"<[^>]+>", " ", e.get("summary", ""))[:1500], _dt(when), [ticker]))
    return out


def fetch_wires() -> List[NewsItem]:
    out: List[NewsItem] = []
    for name, url in WIRES.items():
        try:
            r = httpx.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 anchorline-pilot"}, follow_redirects=True)
            r.raise_for_status()
            out += parse_feed_entries([dict(e) for e in feedparser.parse(r.text).entries], name)
        except Exception as exc:
            log.warning("wire %s failed: %s", name, exc)
    return out
