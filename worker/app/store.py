"""Postgres access (audit store). Alpaca stays the source of truth; this mirrors and explains."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import text

log = logging.getLogger(__name__)


class Store:
    def __init__(self, engine):
        self.e = engine

    # --- config (R10) --------------------------------------------------------
    def active_config(self, now: Optional[datetime] = None):
        with self.e.begin() as c:
            row = c.execute(text(
                "select version, settings_json, standing_instructions from config_versions "
                "where effective_at <= :now order by effective_at desc, version desc limit 1"),
                {"now": now or datetime.now(timezone.utc)}).one()
        return row.version, dict(row.settings_json), row.standing_instructions

    # --- sources / news ------------------------------------------------------
    def source(self, name: str):
        with self.e.begin() as c:
            return c.execute(text("select id, trust from sources where name=:n"), {"n": name}).one_or_none()

    def insert_news(self, source_id: int, it, dup_of: Optional[int] = None) -> Optional[int]:
        with self.e.begin() as c:
            r = c.execute(text(
                "insert into news_items (source_id,url,headline,excerpt,published_at,tickers,dup_of) "
                "values (:s,:u,:h,:x,:p,:t,:d) on conflict (url) do nothing returning id"),
                {"s": source_id, "u": it.url, "h": it.headline, "x": it.excerpt, "p": it.published_at,
                 "t": it.tickers, "d": dup_of}).one_or_none()
        return r.id if r else None

    def news_id_by_headline(self, headline: str, since: datetime) -> Optional[int]:
        with self.e.begin() as c:
            r = c.execute(text("select id from news_items where lower(headline)=lower(:h) and published_at>=:s "
                               "and dup_of is null order by published_at limit 1"), {"h": headline, "s": since}).one_or_none()
        return r.id if r else None

    def corroboration(self, news_item_id: int) -> int:
        with self.e.begin() as c:
            return 1 + c.execute(text("select count(*) from news_items where dup_of=:i"), {"i": news_item_id}).scalar()

    # --- signals ---------------------------------------------------------------
    def insert_signal(self, news_item_id: int, ticker: str, out, score: float, model: str) -> int:
        with self.e.begin() as c:
            return c.execute(text(
                "insert into signals (news_item_id,ticker,event_type,direction,materiality,confidence,novelty,score,"
                "rationale,model) values (:n,:t,:e,:d,:m,:c,:nv,:s,:r,:mo) returning id"),
                {"n": news_item_id, "t": ticker, "e": out.event_type, "d": out.direction, "m": out.materiality,
                 "c": out.confidence, "nv": out.novelty, "s": score, "r": out.rationale, "mo": model}).scalar()

    def pending_signals(self, since: datetime) -> List[Dict[str, Any]]:
        with self.e.begin() as c:
            rows = c.execute(text(
                "select s.id signal_id, s.ticker, s.score, s.direction, s.news_item_id, n.url news_url, "
                "n.published_at news_published_at, src.name news_source, s.rationale "
                "from signals s join news_items n on n.id=s.news_item_id join sources src on src.id=n.source_id "
                "where s.decision='pending' and n.published_at >= :since order by s.score desc"), {"since": since}).mappings().all()
        return [dict(r) for r in rows]

    def decide(self, signal_id: int, decision: str, reason: Optional[str]) -> None:
        with self.e.begin() as c:
            c.execute(text("update signals set decision=:d, reject_reason=:r where id=:i"),
                      {"d": decision, "r": reason, "i": signal_id})

    def risk_checks(self, signal_id: int, checks, version: int) -> None:
        with self.e.begin() as c:
            for k in checks:
                c.execute(text("insert into risk_checks (signal_id,rule_id,passed,detail,config_version) "
                               "values (:s,:r,:p,:d,:v)"),
                          {"s": signal_id, "r": k.rule_id, "p": k.passed, "d": k.detail, "v": version})

    # --- trades --------------------------------------------------------------------
    def open_trade(self, signal_id, ticker, entry_order_id, qty, entry_px, opened_at, due_by) -> int:
        with self.e.begin() as c:
            return c.execute(text(
                "insert into trades (signal_id,ticker,entry_order_id,qty,entry_px,opened_at,due_by) "
                "values (:s,:t,:o,:q,:p,:a,:d) returning id"),
                {"s": signal_id, "t": ticker, "o": entry_order_id, "q": qty, "p": entry_px, "a": opened_at, "d": due_by}).scalar()

    def close_trade(self, trade_id, exit_px, exit_reason, exit_order_id, closed_at) -> None:
        with self.e.begin() as c:
            c.execute(text(
                "update trades set exit_px=:p, exit_reason=:r, exit_order_id=:o, closed_at=:c, "
                "pnl=(:p - entry_px)*qty where id=:i and closed_at is null"),
                {"p": exit_px, "r": exit_reason, "o": exit_order_id, "c": closed_at, "i": trade_id})

    def open_trades(self) -> List[Dict[str, Any]]:
        with self.e.begin() as c:
            rows = c.execute(text("select id, signal_id, ticker, qty, entry_px, opened_at, due_by from trades "
                                  "where closed_at is null order by id")).mappings().all()
        return [dict(r) for r in rows]

    def closed_today(self, day_start: datetime) -> int:
        with self.e.begin() as c:
            return c.execute(text("select count(*) from trades where closed_at >= :d"), {"d": day_start}).scalar()

    def opened_today(self, day_start: datetime) -> int:
        with self.e.begin() as c:
            return c.execute(text("select count(*) from trades where opened_at >= :d"), {"d": day_start}).scalar()

    def negative_signals_for(self, tickers: List[str], since: datetime) -> List[Dict[str, Any]]:
        if not tickers:
            return []
        with self.e.begin() as c:
            rows = c.execute(text(
                "select s.id, s.ticker from signals s join news_items n on n.id=s.news_item_id "
                "where s.direction='negative' and s.decision='pending' and s.ticker = any(:t) and n.published_at>=:s"),
                {"t": tickers, "s": since}).mappings().all()
        return [dict(r) for r in rows]

    # --- cost ------------------------------------------------------------------------
    def cost(self, kind, model=None, tokens_in=None, tokens_out=None, usd=0.0) -> None:
        with self.e.begin() as c:
            c.execute(text("insert into cost_events (kind,model,tokens_in,tokens_out,usd) values (:k,:m,:i,:o,:u)"),
                      {"k": kind, "m": model, "i": tokens_in, "o": tokens_out, "u": usd})

    def spent_since(self, since: datetime) -> float:
        with self.e.begin() as c:
            return float(c.execute(text("select coalesce(sum(usd),0) from cost_events where kind='llm' and at>=:s"),
                                   {"s": since}).scalar())

    def log(self, kind: str, **kw) -> None:
        log.warning("event %s %s", kind, json.dumps(kw, default=str))
