from datetime import datetime, timezone

from ingest.normalize import NewsItem, dedupe, parse_alpaca_news, parse_feed_entries, is_fresh

UTC = timezone.utc


def item(url, headline, ts="2026-12-15T13:00:00+00:00", source="Alpaca News (Benzinga)", tickers=("AAPL",)):
    return NewsItem(source=source, url=url, headline=headline, excerpt="", published_at=datetime.fromisoformat(ts),
                    tickers=list(tickers))


def test_parse_alpaca_news():
    raw = {"news": [{"id": 1, "headline": "Acme beats", "summary": "s", "url": "https://x.com/a",
                     "created_at": "2026-12-15T13:00:00Z", "symbols": ["ACME"], "source": "benzinga"}]}
    out = parse_alpaca_news(raw)
    assert out[0].tickers == ["ACME"] and out[0].url == "https://x.com/a" and out[0].published_at.tzinfo


def test_parse_alpaca_news_skips_items_without_url():
    assert parse_alpaca_news({"news": [{"headline": "x", "created_at": "2026-12-15T13:00:00Z", "symbols": []}]}) == []


def test_dedupe_by_url_and_near_identical_headline_keeps_earliest():
    a = item("https://x/1", "Acme Corp beats Q4 estimates", "2026-12-15T13:00:00+00:00")
    b = item("https://x/1", "Acme Corp beats Q4 estimates", "2026-12-15T13:01:00+00:00")
    c = item("https://y/2", "ACME Corp beats Q4 estimates!", "2026-12-15T14:00:00+00:00")
    d = item("https://z/3", "Totally different headline", "2026-12-15T14:00:00+00:00")
    primaries, dups = dedupe([c, b, a, d])
    assert [p.url for p in primaries] == ["https://x/1", "https://z/3"]
    assert len(dups) == 2 and {x.url for x in dups} == {"https://x/1", "https://y/2"}


def test_dedupe_headline_window_is_six_hours():
    a = item("https://x/1", "Same headline", "2026-12-15T01:00:00+00:00")
    b = item("https://y/2", "Same headline", "2026-12-15T09:00:00+00:00")
    primaries, dups = dedupe([a, b])
    assert len(primaries) == 2 and dups == []


def test_is_fresh_18_hours():
    now = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)
    assert is_fresh(item("u", "h", "2026-12-15T10:00:00+00:00"), now)
    assert not is_fresh(item("u", "h", "2026-12-14T20:00:00+00:00"), now)


def test_parse_feed_entries_uses_link_and_published():
    entries = [{"title": "Acme announces buyback", "link": "https://wire/1", "summary": "text",
                "published": "Tue, 15 Dec 2026 13:00:00 GMT"}, {"title": "no link"}]
    out = parse_feed_entries(entries, "GlobeNewswire")
    assert len(out) == 1 and out[0].source == "GlobeNewswire" and out[0].published_at.tzinfo
