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

    # --- inbox (F8) ------------------------------------------------------------------
    def email_seen(self, message_id: str) -> bool:
        with self.e.begin() as c:
            return c.execute(text("select 1 from emails where message_id=:m"), {"m": message_id}).first() is not None

    def insert_email(self, message_id, from_addr, auth_result, subject, received_at) -> int:
        with self.e.begin() as c:
            return c.execute(text("insert into emails (message_id,from_addr,auth_result,subject,received_at) "
                                  "values (:m,:f,:a,:s,:r) returning id"),
                             {"m": message_id, "f": from_addr, "a": auth_result, "s": subject, "r": received_at}).scalar()

    def set_email_action(self, message_id, classification, action, reply_id=None) -> None:
        with self.e.begin() as c:
            c.execute(text("update emails set classification=:c, action_taken=:a, reply_id=:r where message_id=:m"),
                      {"c": classification, "a": action, "r": reply_id, "m": message_id})

    def held_email(self):
        with self.e.begin() as c:
            r = c.execute(text("select message_id, action_taken from emails where action_taken like 'held:%' "
                               "order by received_at desc limit 1")).mappings().one_or_none()
        return dict(r) if r else None

    def new_config_version(self, settings, standing, effective_at, email_id, note) -> int:
        with self.e.begin() as c:
            return c.execute(text("insert into config_versions (settings_json,standing_instructions,effective_at,source_email_id,note) "
                                  "values (cast(:s as jsonb),:t,:e,:m,:n) returning version"),
                             {"s": json.dumps(settings), "t": standing, "e": effective_at, "m": email_id, "n": note}).scalar()

    # --- learning (F7) -------------------------------------------------------------------
    def signals_for_outcome(self, horizon: int) -> List[Dict[str, Any]]:
        col = "outcome_1d" if horizon == 1 else "outcome_3d"
        with self.e.begin() as c:
            rows = c.execute(text(
                "select s.id signal_id, n.source_id, s.ticker, s.direction, s.created_at, "
                "exists(select 1 from trades t where t.signal_id=s.id) traded from signals s "
                "join news_items n on n.id=s.news_item_id where s." + col + " is null "
                "and s.created_at <= now() - make_interval(days => :d) order by s.id limit 200"), {"d": horizon}).mappings().all()
        return [dict(r) for r in rows]

    def source_params(self, source_id: int):
        with self.e.begin() as c:
            r = c.execute(text("select alpha, beta from sources where id=:i"), {"i": source_id}).one()
        return float(r.alpha), float(r.beta)

    def set_outcome(self, signal_id: int, horizon: int, ret: float) -> None:
        col = "outcome_1d" if horizon == 1 else "outcome_3d"
        with self.e.begin() as c:
            c.execute(text("update signals set " + col + "=:r where id=:i"), {"r": ret, "i": signal_id})

    def apply_trust(self, source_id, signal_id, outcome, a0, a1, b0, b1, weight) -> None:
        with self.e.begin() as c:
            c.execute(text("update sources set alpha=:a, beta=:b where id=:i"), {"a": a1, "b": b1, "i": source_id})
            c.execute(text("insert into trust_updates (source_id,signal_id,outcome,alpha_before,alpha_after,beta_before,beta_after) "
                           "values (:s,:g,:o,:a0,:a1,:b0,:b1)"),
                      {"s": source_id, "g": signal_id, "o": outcome, "a0": a0, "a1": a1, "b0": b0, "b1": b1})

    # --- reports and snapshots (F9) -------------------------------------------------------
    def snapshot_equity(self, at, equity, cash, positions_value, spy_close) -> None:
        with self.e.begin() as c:
            c.execute(text("insert into equity_snapshots (at,equity,cash,positions_value,spy_close) values (:a,:e,:c,:p,:s) "
                           "on conflict (at) do nothing"), {"a": at, "e": equity, "c": cash, "p": positions_value, "s": spy_close})

    def equity_bounds(self, before):
        with self.e.begin() as c:
            first = c.execute(text("select equity from equity_snapshots order by at limit 1")).scalar()
            prev = c.execute(text("select equity from equity_snapshots where at < :b order by at desc limit 1"), {"b": before}).scalar()
        return first, prev

    def report_exists(self, day, kind: str) -> bool:
        with self.e.begin() as c:
            return c.execute(text("select 1 from reports where date=:d and kind=:k and sent_at is not null"), {"d": day, "k": kind}).first() is not None

    def save_report(self, day, kind, html_body, message_id) -> None:
        with self.e.begin() as c:
            c.execute(text("insert into reports (date,kind,html,sent_at,message_id) values (:d,:k,:h,now(),:m) "
                           "on conflict (date,kind) do update set html=excluded.html, sent_at=now(), message_id=excluded.message_id"),
                      {"d": day, "k": kind, "h": html_body, "m": message_id})

    def report_rows(self, since: datetime) -> Dict[str, Any]:
        with self.e.begin() as c:
            m = lambda q, p=None: [dict(r) for r in c.execute(text(q), p or {"s": since}).mappings().all()]
            opened = m("select t.ticker, t.qty, t.entry_px, t.opened_at \"at\", s.rationale, n.url from trades t join signals s on s.id=t.signal_id "
                       "join news_items n on n.id=s.news_item_id where t.opened_at >= :s order by t.opened_at")
            closed = m("select t.ticker, t.qty, t.exit_px, t.exit_reason, t.pnl, s.rationale, n.url from trades t join signals s on s.id=t.signal_id "
                       "join news_items n on n.id=s.news_item_id where t.closed_at >= :s order by t.closed_at")
            quiet = m("select s.ticker, n.headline, s.score, coalesce(s.reject_reason,'not decided') reason from signals s "
                      "join news_items n on n.id=s.news_item_id where s.created_at >= :s and s.decision in ('rejected','skipped','pending') "
                      "order by s.score desc limit 3")
            emails = m("select from_addr \"from\", coalesce(subject,'') subject, coalesce(action_taken,'unprocessed') action from emails where received_at >= :s order by received_at")
            trust = m("select so.name source, round((tu.alpha_before/(tu.alpha_before+tu.beta_before))::numeric,3)::float before, "
                      "round((tu.alpha_after/(tu.alpha_after+tu.beta_after))::numeric,3)::float after, tu.outcome, tu.signal_id "
                      "from trust_updates tu join sources so on so.id=tu.source_id where tu.at >= :s order by tu.at")
            changes = m("select note, to_char(effective_at,'YYYY-MM-DD HH24:MI') eff from config_versions where version>1 and effective_at >= :s")
            cost = m("select kind, sum(usd)::float usd from cost_events where at >= :s group by kind")
            rt = c.execute(text("select count(*) from trades where closed_at is not null")).scalar()
            dues = {r["ticker"]: r["due_by"] for r in m("select ticker, due_by from trades where closed_at is null", {})}
        return dict(opened=opened, closed=closed, quiet=quiet, emails=emails, trust=trust,
                    changes=["%s (effective %s)" % (x["note"], x["eff"]) for x in changes],
                    cost={x["kind"]: x["usd"] for x in cost}, round_trips=rt, dues=dues)

    def save_positions(self, rows) -> None:
        """Mirror Alpaca positions (replace the whole set) for the dashboard."""
        with self.e.begin() as c:
            c.execute(text("delete from positions_live"))
            for r in rows:
                c.execute(text("insert into positions_live (ticker,qty,avg_entry_px,last_px,market_value,unrealized_pl) "
                               "values (:t,:q,:a,:l,:m,:u)"),
                          {"t": r.symbol, "q": float(r.qty), "a": float(r.avg_entry_price), "l": float(r.current_price),
                           "m": float(r.market_value), "u": float(r.unrealized_pl)})
