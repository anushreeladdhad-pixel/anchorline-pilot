from datetime import datetime, timezone

from report.daily import build_report
from inbox.imap import parse_raw

UTC = timezone.utc


def base(**kw):
    d = dict(kind="daily", date="2026-12-16", equity=101_000.0, start_equity=100_000.0, prev_equity=100_500.0, cash=60_000.0,
             round_trips=3, daily_target=5, opened=[], closed=[], open_positions=[], settings={"position_cap_pct": 10},
             standing="", config_changes=[], emails=[], trust_updates=[], cost={"llm": 1.2, "hosting": 0.5}, quiet_reasons=[],
             dashboard_url="https://example.com/karthik")
    d.update(kw)
    return d


def test_report_contains_all_sections_and_dashboard_link():
    r = build_report(base())
    for s in ("Portfolio", "Progress to 20 trades", "Trades", "Open positions", "Conditions in force", "Emails received",
              "Source trust changes", "Running cost, yesterday"):
        assert s in r["text"] and s in r["html"]
    assert "https://example.com/karthik" in r["text"] and "3 round trips completed of 20" in r["text"]


def test_quiet_day_says_nothing_traded_and_names_blockers():
    r = build_report(base(quiet_reasons=[dict(ticker="ACME", headline="Acme beats", score=0.2, reason="R6: score below threshold")]))
    assert "Nothing was traded" in r["text"] and "R6" in r["text"] and "ACME" in r["text"]


def test_trade_lines_include_reason_and_source_link_and_dual_timezones():
    t = dict(ticker="ACME", qty=60, entry_px=100.0, at=datetime(2026, 12, 16, 15, 0, tzinfo=UTC), rationale="Raised guidance.", url="https://sec.gov/x")
    r = build_report(base(opened=[t]))
    assert "https://sec.gov/x" in r["text"] and "Raised guidance." in r["text"] and "IST" in r["text"] and "ET" in r["text"]


def test_html_escapes_untrusted_text():
    t = dict(ticker="ACME", qty=1, entry_px=1.0, at=datetime(2026, 12, 16, 15, tzinfo=UTC), rationale="<script>x</script>", url="u")
    assert "<script>" not in build_report(base(opened=[t]))["html"]


def test_final_report_subject():
    assert "FINAL" in build_report(base(kind="final"))["subject"]


def test_parse_raw_email_reads_text_and_auth_headers():
    raw = (b"From: Karthik <squad_1@pg27.mesaschool.co>\r\nTo: x@y.z\r\nSubject: Cap\r\nMessage-ID: <abc@x>\r\n"
           b"Authentication-Results: mx.google.com; dkim=pass; spf=pass; dmarc=pass\r\nDate: Tue, 16 Dec 2026 10:00:00 +0000\r\n"
           b"Content-Type: text/plain\r\n\r\nPlease cap at 5%.\r\n")
    p = parse_raw(raw)
    assert p.message_id == "<abc@x>" and "cap at 5%" in p.body and "dmarc=pass" in p.auth_results and not p.auto_submitted
