"""Milestone 3 job bodies: inbox poll, daily report, shadow scoring + equity snapshot."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, List
from zoneinfo import ZoneInfo

from app.mailer import send_email
from inbox.handler import InboxHandler
from inbox.imap import poll_unseen
from learning.trust import run_shadow_scoring
from report.daily import build_report
from risk.gate import GateConfig, cap_trim_plan

log = logging.getLogger(__name__)
ET, UTC = ZoneInfo("America/New_York"), timezone.utc
START_EQUITY = 100_000.0


class M3Jobs:
    def __init__(self, settings, broker, store, llm, dashboard_url: str = "", pipe=None):
        self.s, self.broker, self.store, self.llm, self.pipe = settings, broker, store, llm, pipe
        self.dashboard_url = dashboard_url or "(dashboard URL not set yet)"

    # -- mail out ------------------------------------------------------------------------
    def _send(self, to: str, subject: str, body: str, in_reply_to=None) -> str:
        headers = {"In-Reply-To": in_reply_to, "References": in_reply_to} if in_reply_to else None
        return send_email(self.s, to, subject, body, headers=headers)

    def _status(self) -> str:
        acct = self.broker.client.get_account()
        pos = self.broker.positions()
        return "Status: equity $%s, cash $%s, %d open position(s): %s." % (
            "{:,.2f}".format(float(acct.equity)), "{:,.2f}".format(float(acct.cash)), len(pos),
            ", ".join("%s x%s" % (p.symbol, p.qty) for p in pos) or "none")

    def _impact(self, new_settings: dict) -> List[str]:
        cfg = GateConfig.from_settings(new_settings)
        equity = float(self.broker.client.get_account().equity)
        pos = {p.symbol: (float(p.qty), float(p.current_price)) for p in self.broker.positions()}
        return ["%s will be trimmed by %d shares at the next monitor tick (%s)" % (t.ticker, t.qty, t.reason)
                for t in cap_trim_plan(pos, equity, cfg)]

    # -- F8 --------------------------------------------------------------------------------
    def inbox_poll(self) -> int:
        h = InboxHandler(self.store, self.llm, self._send, self.s.authorised_sender, self._status, self._impact,
                         cost_cb=self.store.cost)
        return poll_unseen(self.s.imap_host, self.s.mail_address, self.s.mail_app_password, h.handle,
                            only_from=self.s.authorised_sender if self.s.inbox_authorised_only else None)

    # -- F9 ----------------------------------------------------------------------------------
    def daily_report(self, kind: str = "daily") -> str:
        now = datetime.now(UTC)
        day = now.astimezone(ET).date()
        if self.store.report_exists(day, kind):
            return "already sent"
        since = now - timedelta(hours=24)
        rows = self.store.report_rows(since)
        acct = self.broker.client.get_account()
        equity, cash = float(acct.equity), float(acct.cash)
        first, prev = self.store.equity_bounds(now.replace(hour=0, minute=0, second=0, microsecond=0))
        version, settings, standing = self.store.active_config(now)
        positions = []
        for p in self.broker.positions():
            positions.append(dict(ticker=p.symbol, qty=int(float(p.qty)), weight=float(p.market_value) / equity * 100.0,
                                  pnl=float(p.unrealized_pl), due_by=rows["dues"].get(p.symbol, now)))
        data = dict(kind=kind, date=str(day), equity=equity, cash=cash, start_equity=first or START_EQUITY,
                    prev_equity=prev or first or START_EQUITY, round_trips=rows["round_trips"],
                    daily_target=int(settings.get("daily_roundtrip_target", 5)), opened=rows["opened"], closed=rows["closed"],
                    open_positions=positions, settings=settings, standing=standing, config_changes=rows["changes"],
                    emails=rows["emails"], trust_updates=rows["trust"], cost=rows["cost"] or {"llm": 0.0},
                    quiet_reasons=rows["quiet"], dashboard_url=self.dashboard_url)
        rep = build_report(data)
        mid = send_email(self.s, self.s.report_to, rep["subject"], rep["text"], rep["html"])
        self.store.save_report(day, kind, rep["html"], mid)
        return mid

    # -- post close: equity snapshot + shadow scoring (F7) -----------------------------------------
    def post_close(self) -> Dict[str, int]:
        now = datetime.now(UTC)
        acct = self.broker.client.get_account()
        pos_val = sum(float(p.market_value) for p in self.broker.positions())
        spy = None
        try:
            spy = float(self.broker.latest_quote("SPY").ask_price)
        except Exception:
            pass
        self.store.snapshot_equity(now, float(acct.equity), float(acct.cash), pos_val, spy)
        out = {}
        for h in (1, 3):
            out["shadow_%dd" % h] = run_shadow_scoring(_Adapter(self.store, self.broker, h), h, lambda sym, row: row["target"] if sym != "SPY" else row["spy_target"])
        if now.astimezone(ET).date() >= date(2026, 12, 18):
            out["final_report"] = self.daily_report("final") is not None   # wrap-up after the last close
        return out


class _Adapter:
    """Adds base and target prices (from daily bars) to the store's pending signals for run_shadow_scoring."""

    def __init__(self, store, broker, horizon):
        self.store, self.broker, self.h = store, broker, horizon

    def _closes(self, sym, start, end):
        return [(b.timestamp.date(), float(b.close)) for b in self.broker.day_bars_close(sym, start, end)]

    def signals_needing_outcome(self, horizon):
        out = []
        for r in self.store.signals_for_outcome(horizon):
            start = r["created_at"] - timedelta(days=5)
            end = datetime.now(UTC) - timedelta(minutes=20)
            try:
                s, spy = self._closes(r["ticker"], start, end), self._closes("SPY", start, end)
            except Exception:
                continue
            d0 = r["created_at"].astimezone(ET).date()
            idx = [i for i, (d, _) in enumerate(s) if d <= d0]
            if not idx or idx[-1] + horizon >= len(s):
                continue
            i = idx[-1]
            sd = {d: c for d, c in spy}
            base_spy = sd.get(s[i][0]); tgt_spy = sd.get(s[i + horizon][0])
            if not base_spy or not tgt_spy:
                continue
            out.append(dict(r, base=s[i][1], target=s[i + horizon][1], spy_base=base_spy, spy_target=tgt_spy))
        return out

    def source_params(self, sid): return self.store.source_params(sid)
    def set_outcome(self, sid, h, ret): self.store.set_outcome(sid, h, ret)
    def apply_trust(self, *a): self.store.apply_trust(*a)
