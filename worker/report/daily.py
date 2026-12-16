"""F9: daily and final report. Pure HTML/text rendering from a data dict (store.report_data)."""
from __future__ import annotations

import html
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

ET, IST = ZoneInfo("America/New_York"), ZoneInfo("Asia/Kolkata")


def _money(x) -> str:
    return "${:,.2f}".format(float(x or 0))


def _pct(x) -> str:
    return "{:+.2f}%".format(float(x or 0))


def _ts(dt) -> str:
    return "%s IST / %s ET" % (dt.astimezone(IST).strftime("%d %b %H:%M"), dt.astimezone(ET).strftime("%H:%M"))


def build_report(d: Dict[str, Any]) -> Dict[str, str]:
    """Returns {subject, text, html}. Every section from PRD F9.2; quiet days explained (F9.3)."""
    kind = d.get("kind", "daily")
    subject = "Anchorline %s report, %s" % ("FINAL wrap-up" if kind == "final" else "daily", d["date"])
    L: List[str] = []
    H: List[str] = []

    def sec(title, lines):
        L.append("\n== %s ==" % title)
        L.extend(lines or ["(none)"])
        H.append("<h3>%s</h3><ul>%s</ul>" % (html.escape(title), "".join("<li>%s</li>" % html.escape(x) for x in (lines or ["(none)"]))))

    eq = d["equity"]
    sec("Portfolio", ["Value %s. Since start %s (%s). Since yesterday %s (%s)." % (
        _money(eq), _money(eq - d["start_equity"]), _pct((eq / d["start_equity"] - 1) * 100),
        _money(eq - d["prev_equity"]), _pct((eq / d["prev_equity"] - 1) * 100)),
        "Cash %s." % _money(d["cash"])])
    sec("Progress to 20 trades", ["%d round trips completed of 20 (target about %d a day). %d open." % (
        d["round_trips"], d["daily_target"], len(d["open_positions"]))])
    trades = []
    for t in d["opened"]:
        trades.append("OPENED %s x%d @ %s, %s. Why: %s. Source: %s" % (t["ticker"], t["qty"], _money(t["entry_px"]), _ts(t["at"]), t["rationale"], t["url"]))
    for t in d["closed"]:
        trades.append("CLOSED %s x%d @ %s (%s), P&L %s. Entry reason: %s. Source: %s" % (
            t["ticker"], t["qty"], _money(t["exit_px"]), t["exit_reason"], _money(t["pnl"]), t["rationale"], t["url"]))
    if not trades:
        why = d.get("quiet_reasons") or []
        trades = ["Nothing was traded since the last report."] + ["Top candidate blocked: %s %s (score %.2f): %s" % (
            r["ticker"], r["headline"], r["score"], r["reason"]) for r in why[:3]]
        if not why:
            trades.append("No scored candidates passed triage in this period.")
    sec("Trades", trades)
    sec("Open positions", ["%s x%d, weight %.1f%%, P&L %s, exit due by %s ET" % (
        p["ticker"], p["qty"], p["weight"], _money(p["pnl"]), p["due_by"].astimezone(ET).strftime("%a %d %b 15:45")) for p in d["open_positions"]])
    sec("Conditions in force", ["%s = %s" % (k, v) for k, v in sorted(d["settings"].items())] +
        (["Standing instructions: " + d["standing"]] if d["standing"] else []) +
        ["Change received: %s" % c for c in d["config_changes"]])
    sec("Emails received", ["%s | %s | %s" % (e["from"], e["subject"], e["action"]) for e in d["emails"]])
    sec("Source trust changes", ["%s: %.2f -> %.2f (%s on signal %s)" % (u["source"], u["before"], u["after"], u["outcome"], u["signal_id"]) for u in d["trust_updates"]])
    sec("Running cost, yesterday", ["LLM %s, hosting %s, API %s. Total %s." % (
        _money(d["cost"].get("llm", 0)), _money(d["cost"].get("hosting", 0)), _money(d["cost"].get("api", 0)), _money(sum(d["cost"].values())))])
    if d.get("exceptions"):
        sec("Exceptions", d["exceptions"])
    L.append("\nDashboard: %s" % d["dashboard_url"])
    H.append('<p>Dashboard: <a href="%s">%s</a></p>' % (html.escape(d["dashboard_url"]), html.escape(d["dashboard_url"])))
    return {"subject": subject, "text": "\n".join(L).strip(), "html": "<html><body><h2>%s</h2>%s</body></html>" % (html.escape(subject), "".join(H))}
