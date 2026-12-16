"""Job bodies for Milestone 2: ingest + score, entry window, risk monitor, time stops, pre-market trim.

Every order goes through risk.gate.evaluate and then execution.executor. The LLM modules never touch the broker.
"""
from __future__ import annotations

import dataclasses
import logging
import time
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Callable, Dict, List, Optional
from zoneinfo import ZoneInfo

from execution.executor import Executor, ExitBlocked
from ingest.normalize import NewsItem, dedupe, is_fresh
from risk.gate import (
    AccountState, GateConfig, MarketContext, Proposal, cap_trim_plan, due_by_date, evaluate, time_stop_positions,
)
from signals.scoring import compute_score, resolve_ticker

# Failures that can clear within minutes. A signal that fails only these is kept pending, not rejected for good.
TRANSIENT_RULES = frozenset({"WINDOW", "QUOTE"})

log = logging.getLogger(__name__)
ET = ZoneInfo("America/New_York")
UTC = timezone.utc
PILOT_START, PILOT_END = date(2026, 12, 14), date(2026, 12, 18)
MAX_SCORED_PER_RUN = 30


class Pipeline:
    def __init__(self, broker, store, executor: Executor, scorer=None, fetchers: Optional[List[Callable]] = None,
                 market_fn: Optional[Callable[[], MarketContext]] = None, days_fn: Optional[Callable[[], List[date]]] = None,
                 now_fn: Callable[[], datetime] = lambda: datetime.now(UTC), alert: Callable[[str], None] = lambda m: None):
        self.broker, self.store, self.ex, self.scorer = broker, store, executor, scorer
        self.fetchers = fetchers or []
        self._market_fn, self._days_fn, self.now, self.alert = market_fn, days_fn, now_fn, alert
        self._assets: Dict[str, str] = {}
        self._vol_cache: Dict[str, float] = {}

    # --- market info (never hardcode hours: Alpaca clock and calendar) -------------
    def market(self) -> MarketContext:
        if self._market_fn:
            return self._market_fn()
        clock = self.broker.clock()
        today = clock.timestamp.astimezone(ET).date()
        cal = self.broker.market_days(today, today)
        if not cal:
            return MarketContext(clock.timestamp, clock.timestamp, clock.timestamp, False, False)
        d = cal[0]
        o = d.open if isinstance(d.open, datetime) else datetime.combine(today, d.open)
        c = d.close if isinstance(d.close, datetime) else datetime.combine(today, d.close)
        o = o.replace(tzinfo=ET) if o.tzinfo is None else o.astimezone(ET)
        c = c.replace(tzinfo=ET) if c.tzinfo is None else c.astimezone(ET)
        return MarketContext(clock.timestamp.astimezone(ET), o, c, bool(clock.is_open), today >= PILOT_END)

    def trading_days(self) -> List[date]:
        if self._days_fn:
            return self._days_fn()
        return [d.date for d in self.broker.market_days(PILOT_START, PILOT_END)]

    def config(self):
        version, settings, standing = self.store.active_config(self.now())
        return version, GateConfig.from_settings(settings), standing

    def _account(self) -> AccountState:
        acct = self.broker.client.get_account() if hasattr(self.broker, "client") else None
        pos = {p.symbol: float(p.market_value) for p in self.broker.positions()}
        pending: Dict[str, float] = {}
        total = 0.0
        for o in self.broker.open_orders():
            if "buy" in str(getattr(o, "side", "")).lower():
                notional = float(o.qty or 0) * float(getattr(o, "limit_price", 0) or 0)
                pending[o.symbol] = pending.get(o.symbol, 0.0) + notional
                total += notional
        return AccountState(equity=float(acct.equity), cash=float(acct.cash), open_buy_notional=total,
                            positions=pos, pending_by_ticker=pending, is_paper=True)

    # --- F1+F2+F3: ingest, resolve, score -----------------------------------------------
    def ingest_and_score(self) -> Dict[str, int]:
        now = self.now()
        if self.scorer is None:
            raise RuntimeError("no scorer configured (ANTHROPIC_API_KEY missing): entries disabled")
        items: List[NewsItem] = []
        errors = 0
        for f in self.fetchers:
            try:
                items += f()
            except Exception as exc:
                errors += 1
                log.warning("fetcher failed: %s", exc)
        if self.fetchers and errors == len(self.fetchers):
            raise RuntimeError("all news sources failed")   # degraded mode: job_runs shows the error
        items = [i for i in items if is_fresh(i, now)]
        primaries, dups = dedupe(items)
        if not self._assets:
            self._assets = {a.symbol: (a.name or "") for a in self.broker.assets() if getattr(a, "tradable", False)}
        stored = scored = 0
        _, _, standing = self.config()
        new_primary: List[tuple] = []
        for it in primaries:
            src = self.store.source(it.source)
            if not src:
                continue
            nid = self.store.insert_news(src.id, it)
            if nid:
                stored += 1
                new_primary.append((nid, it, src))
        for it in dups:
            src = self.store.source(it.source)
            primary_id = self.store.news_id_by_headline(it.headline, it.published_at - timedelta(hours=6))
            if src:
                self.store.insert_news(src.id, it, dup_of=primary_id)
        for nid, it, src in new_primary[:MAX_SCORED_PER_RUN]:
            ticker = resolve_ticker(it.tickers, None, it.headline, self._assets, it.excerpt)
            if not ticker:
                continue
            out = self.scorer.score(it.headline, it.excerpt, ticker, standing)
            if out is None:
                continue
            score = compute_score(out.materiality, out.confidence, float(src.trust), self.store.corroboration(nid))
            sid = self.store.insert_signal(nid, ticker, out, score, "claude-sonnet-5-5")
            scored += 1
            if out.conflicts_with_instruction:
                self.store.decide(sid, "rejected", "conflicts with standing instruction")
        return {"fetched": len(items), "stored": stored, "scored": scored}

    # --- F4/F5: entry window --------------------------------------------------------------
    def entry_window(self) -> Dict[str, int]:
        m = self.market()
        version, cfg, _ = self.config()
        now = self.now()
        opened = rejected = 0
        if not m.is_open:
            return {"opened": 0, "rejected": 0}
        # Quota (R5/R6): behind target after 12:00 ET lowers the threshold, never below the floor.
        day_start = m.now.astimezone(ET).replace(hour=0, minute=0, second=0, microsecond=0)
        if m.now.astimezone(ET).hour >= 12 and self.store.opened_today(day_start) < cfg.daily_roundtrip_target // 2:
            cfg = dataclasses.replace(cfg, min_score=max(cfg.score_floor, cfg.min_score - 0.05))
        if cfg.daily_trade_limit is not None and self.store.opened_today(day_start) >= cfg.daily_trade_limit:
            return {"opened": 0, "rejected": 0}
        m_at = time.monotonic()
        for s in self.store.pending_signals(now - timedelta(hours=18)):
            try:
                if time.monotonic() - m_at > 30:     # a long loop must not judge the window on a stale clock
                    m, m_at, now = self.market(), time.monotonic(), self.now()
                account = self._account()
                prop = self._proposal(s, cfg, now)
                decision = evaluate(prop, account, cfg, m)
                self.store.risk_checks(s["signal_id"], decision.checks, version)
                if decision.action == "reject":
                    failed = {c.rule_id for c in decision.checks if not c.passed}
                    if failed and failed <= TRANSIENT_RULES:
                        continue   # only timing or a momentarily wide quote failed: stay pending, retry next run
                    self.store.decide(s["signal_id"], "rejected", decision.reason)
                    rejected += 1
                    continue
                due = due_by_date(m.now.astimezone(ET).date(), self.trading_days(), cfg.max_hold_trading_days)
                due_dt = datetime.combine(due, dtime(15, 45), tzinfo=ET)
                tid = self.ex.enter(s["signal_id"], s["ticker"], decision.qty, prop.limit_price, cfg.stop_pct,
                                    cfg.take_profit_pct, due_dt)
                self.store.decide(s["signal_id"], "approved" if decision.action == "approve" else "resized",
                                  decision.reason if tid else "order did not fill")
                opened += 1 if tid else 0
            except Exception as exc:
                log.exception("entry for signal %s failed", s.get("signal_id"))
                self.store.decide(s["signal_id"], "skipped", "error: %s" % exc)
        return {"opened": opened, "rejected": rejected}

    def _proposal(self, s: dict, cfg: GateConfig, now: datetime) -> Proposal:
        q = self.broker.latest_quote(s["ticker"])
        bid, ask = float(q.bid_price or 0), float(q.ask_price or 0)
        mid = (bid + ask) / 2 if bid and ask else max(bid, ask)
        spread = (ask - bid) / mid * 100 if bid and ask and mid else 99.0
        ts = getattr(q, "timestamp", None)
        age = (now - ts).total_seconds() if ts else 9999.0
        vol = self._vol_cache.get(s["ticker"])
        if vol is None:
            vol = self._vol_cache[s["ticker"]] = self.broker.avg_volume_20d(s["ticker"])
        ref = self.broker.price_at(s["ticker"], s["news_published_at"])
        gap = ((mid - ref) / ref * 100.0) if ref else 0.0   # direction is positive-only, so up-moves count
        return Proposal(
            signal_id=s["signal_id"], ticker=s["ticker"], news_item_id=s["news_item_id"], news_url=s["news_url"],
            news_published_at=s["news_published_at"], news_source=s["news_source"], score=float(s["score"]),
            direction=s["direction"], limit_price=round(ask * 1.003, 2), last_price=mid, avg_volume=vol,
            gap_pct=gap, spread_pct=spread, quote_age_s=age)

    # --- R3 monitor, stops, reconcile, review exits (every 5 min) --------------------------
    def mirror(self) -> None:
        """Equity snapshot and live positions for the dashboard. Never allowed to break the monitor."""
        try:
            acct = self.broker.client.get_account()
            pos = self.broker.positions()
            if hasattr(self.store, "save_positions"):
                self.store.save_positions(pos)
            if hasattr(self.store, "snapshot_equity"):
                spy = None
                try:
                    spy = float(self.broker.latest_quote("SPY").ask_price)
                except Exception:
                    pass
                at = self.now().replace(second=0, microsecond=0)
                self.store.snapshot_equity(at, float(acct.equity), float(acct.cash),
                                           sum(float(p.market_value) for p in pos), spy)
        except Exception:
            log.exception("dashboard mirror failed")

    def risk_monitor(self) -> Dict[str, int]:
        m = self.market()
        _, cfg, _ = self.config()
        acts = self.reconcile(cfg)
        self.mirror()
        if not m.is_open:
            return acts
        acct = self.broker.client.get_account()
        equity = float(acct.equity)
        pos = {p.symbol: (float(p.qty), float(p.current_price)) for p in self.broker.positions()}
        trades = {t["ticker"]: t for t in self.store.open_trades()}
        for tr in cap_trim_plan(pos, equity, cfg):
            t = trades.get(tr.ticker)
            if t:
                self._exit(t, "cap_trim", tr.qty, cfg)
                acts["trims"] = acts.get("trims", 0) + 1
        # contradicting news on a held stock -> review exit (F3.4/F6)
        for neg in self.store.negative_signals_for(list(trades), self.now() - timedelta(hours=18)):
            t = trades.get(neg["ticker"])
            if t:
                self._exit(t, "negative_news", None, cfg)
                self.store.decide(neg["id"], "approved", "review exit on held position")
                acts["review_exits"] = acts.get("review_exits", 0) + 1
        return acts

    def premarket_cap_check(self) -> Dict[str, int]:
        _, cfg, _ = self.config()
        equity = float(self.broker.client.get_account().equity)
        pos = {p.symbol: (float(p.qty), float(p.current_price)) for p in self.broker.positions()}
        trades = {t["ticker"]: t for t in self.store.open_trades()}
        n = 0
        for tr in cap_trim_plan(pos, equity, cfg):
            t = trades.get(tr.ticker)
            if t:
                self._exit(t, "cap_trim", tr.qty, cfg, extended_hours=True)
                n += 1
        return {"trims": n}

    def time_stop_exits(self) -> Dict[str, int]:
        m = self.market()
        _, cfg, _ = self.config()
        trades = self.store.open_trades()
        entries = {t["ticker"]: t["opened_at"].astimezone(ET).date() for t in trades}
        due = time_stop_positions(entries, m.now, self.trading_days(), cfg.max_hold_trading_days, m.final_day)
        by_t = {t["ticker"]: t for t in trades}
        n = 0
        for tk in due:
            if self._exit(by_t[tk], "end_of_pilot" if m.final_day else "time_stop", None, cfg):
                n += 1
        return {"exits": n}

    def _exit(self, trade: dict, reason: str, qty: Optional[int], cfg: GateConfig, extended_hours: bool = False) -> bool:
        try:
            self.ex.exit_position(trade["id"], trade["ticker"], reason, qty=qty, stop_pct=cfg.stop_pct,
                                  take_profit_pct=cfg.take_profit_pct, extended_hours=extended_hours)
            return True
        except ExitBlocked as exc:
            self.alert("EXIT BLOCKED %s (%s): %s" % (trade["ticker"], reason, exc))
            return False
        except Exception as exc:
            log.exception("exit %s failed", trade["ticker"])
            self.alert("EXIT FAILED %s (%s): %s" % (trade["ticker"], reason, exc))
            return False

    # --- reconcile: Alpaca is the source of truth ----------------------------------------------
    def reconcile(self, cfg: Optional[GateConfig] = None) -> Dict[str, int]:
        if cfg is None:
            _, cfg, _ = self.config()
        acts = {"closed": 0, "protected": 0}
        positions = {p.symbol: p for p in self.broker.positions()}
        open_sells = {}
        for o in self.broker.open_orders():
            if "sell" in str(getattr(o, "side", "")).lower():
                open_sells[o.symbol] = open_sells.get(o.symbol, 0) + int(float(o.qty or 0))
        for t in self.store.open_trades():
            if t["ticker"] not in positions:   # closed at Alpaca by a stop, target or manual action
                px, reason, oid = self._find_exit(t)
                self.store.close_trade(t["id"], px, reason, oid, self.now())
                acts["closed"] += 1
        known = {t["ticker"] for t in self.store.open_trades()}
        for sym, p in positions.items():
            qty = int(float(p.qty))
            if sym in known and open_sells.get(sym, 0) < qty:
                try:
                    self.ex.protect(sym, qty - open_sells.get(sym, 0), float(p.avg_entry_price), cfg.stop_pct,
                                    cfg.take_profit_pct, cid="rec-%s-%d-%s" % (sym, qty, self.now().strftime("%m%d%H%M")))
                    acts["protected"] += 1
                except Exception as exc:
                    self.alert("PROTECTION MISSING %s: %s" % (sym, exc))
            elif sym not in known:
                self.alert("Alpaca holds %s with no trade row (not opened by this system)" % sym)
        return acts

    def _find_exit(self, t: dict):
        orders = self.broker.closed_orders(t["ticker"], t["opened_at"])
        for o in orders:
            if "sell" in str(getattr(o, "side", "")).lower() and float(o.filled_qty or 0) > 0:
                typ = str(getattr(getattr(o, "order_type", ""), "value", getattr(o, "order_type", ""))).lower()
                reason = "stop" if "stop" in typ else "take_profit" if "limit" in typ and "oco" in str(getattr(o, "order_class", "")).lower() else "closed_at_broker"
                return float(o.filled_avg_price), reason, str(o.id)
        return float(t["entry_px"]), "closed_at_broker", None
