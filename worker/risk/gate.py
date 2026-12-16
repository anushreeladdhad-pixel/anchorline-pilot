"""Deterministic risk gate (F4). The ONLY path from a proposal to the broker.

Pure functions, no I/O. The LLM can propose; this code approves, resizes or rejects, and every
decision carries the list of rule checks it ran (stored in risk_checks as proof).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, fields
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

# Hard pilot limits. Emailed config can tighten these but never loosen them.
HARD_MAX_CAP_PCT = 10.0
HARD_MIN_RESERVE_PCT = 0.0


@dataclass(frozen=True)
class GateConfig:
    position_cap_pct: float = 10.0
    entry_size_pct: float = 6.0
    trim_at_pct: float = 9.5
    cash_reserve_pct: float = 10.0
    max_hold_trading_days: int = 3
    stop_pct: float = -4.0
    take_profit_pct: float = 8.0
    min_price: float = 5.0
    min_avg_volume: float = 1_000_000.0
    max_gap_pct: float = 8.0
    max_spread_pct: float = 1.0
    max_quote_age_s: float = 60.0
    entry_start_after_open_min: int = 15
    entry_stop_before_close_min: int = 30
    final_day_entry_cutoff_et: str = "13:00"
    min_score: float = 0.30
    score_floor: float = 0.25
    daily_roundtrip_target: int = 5
    daily_trade_limit: Optional[int] = None
    paused: bool = False
    excluded_tickers: Tuple[str, ...] = ()
    allowed_tickers: Optional[Tuple[str, ...]] = None  # e.g. an S&P 500 list from Karthik

    @classmethod
    def from_settings(cls, settings: Optional[dict]) -> "GateConfig":
        names = {f.name for f in fields(cls)}
        kw = {}
        for k, v in (settings or {}).items():
            if k not in names:
                continue
            if k in ("excluded_tickers", "allowed_tickers") and v is not None:
                v = tuple(str(t).upper() for t in v)
            kw[k] = v
        cfg = cls(**kw)
        # Safety: cap cannot be loosened beyond the pilot rule; trim trigger follows the cap.
        cap = min(float(cfg.position_cap_pct), HARD_MAX_CAP_PCT)
        entry = min(float(cfg.entry_size_pct), cap)
        trim = min(float(cfg.trim_at_pct), cap * 0.95)
        reserve = max(float(cfg.cash_reserve_pct), HARD_MIN_RESERVE_PCT)
        return cls(**{**{f.name: getattr(cfg, f.name) for f in fields(cls)},
                      "position_cap_pct": cap, "entry_size_pct": entry, "trim_at_pct": trim,
                      "cash_reserve_pct": reserve})


@dataclass(frozen=True)
class Proposal:
    signal_id: int
    ticker: str
    news_item_id: Optional[int]
    news_url: Optional[str]
    news_published_at: Optional[datetime]
    news_source: Optional[str]
    score: float
    direction: str
    limit_price: float
    last_price: float
    avg_volume: float
    gap_pct: float
    spread_pct: float
    quote_age_s: float
    instruction_conflict: bool = False


@dataclass(frozen=True)
class AccountState:
    equity: float
    cash: float
    open_buy_notional: float = 0.0
    positions: Dict[str, float] = field(default_factory=dict)          # ticker -> market value
    pending_by_ticker: Dict[str, float] = field(default_factory=dict)  # ticker -> open buy notional
    is_paper: bool = True


@dataclass(frozen=True)
class MarketContext:
    now: datetime
    open_at: datetime
    close_at: datetime
    is_open: bool
    final_day: bool = False


@dataclass(frozen=True)
class Check:
    rule_id: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class Decision:
    action: str            # approve | resize | reject
    qty: int
    notional: float
    reason: str
    checks: List[Check]


def _reject(checks: List[Check], reason: str) -> Decision:
    return Decision("reject", 0, 0.0, reason, checks)


def evaluate(p: Proposal, a: AccountState, cfg: GateConfig, m: MarketContext) -> Decision:
    checks: List[Check] = []

    def chk(rule: str, ok: bool, detail: str) -> bool:
        checks.append(Check(rule, ok, detail))
        return ok

    # R9 paper only
    chk("R9", a.is_paper, "paper account" if a.is_paper else "account is not paper")
    # R1 news reference
    has_news = bool(p.news_item_id) and bool(p.news_url) and p.news_published_at is not None and bool(p.news_source)
    chk("R1", has_news, "news_item_id=%s url=%s" % (p.news_item_id, p.news_url) if has_news
        else "missing news reference (id, url, timestamp or source)")
    # R10 active config: pause, exclusions, universe list, daily limit handled by caller via daily_trade_limit
    t = p.ticker.upper()
    r10 = True
    r10_detail = "config ok"
    if cfg.paused:
        r10, r10_detail = False, "pilot paused by config"
    elif t in cfg.excluded_tickers:
        r10, r10_detail = False, "%s excluded by config" % t
    elif cfg.allowed_tickers is not None and t not in cfg.allowed_tickers:
        r10, r10_detail = False, "%s not in allowed universe" % t
    elif p.instruction_conflict:
        r10, r10_detail = False, "conflicts with a standing instruction"
    chk("R10", r10, r10_detail)
    # R6 minimum score (quota can never go below the floor)
    threshold = max(cfg.min_score, cfg.score_floor)
    chk("R6", p.score >= threshold, "score %.3f vs threshold %.3f" % (p.score, threshold))
    # Long only
    chk("LONG", p.direction == "positive", "direction=%s" % p.direction)
    # Universe, gap and quote quality (F2, F3, F5)
    chk("UNIVERSE", p.last_price >= cfg.min_price and p.avg_volume >= cfg.min_avg_volume,
        "price %.2f (min %.2f), avg volume %.0f (min %.0f)" % (p.last_price, cfg.min_price, p.avg_volume, cfg.min_avg_volume))
    chk("GAP", p.gap_pct <= cfg.max_gap_pct, "moved %.2f%% (max %.1f%%)" % (p.gap_pct, cfg.max_gap_pct))
    chk("QUOTE", p.spread_pct <= cfg.max_spread_pct and p.quote_age_s <= cfg.max_quote_age_s,
        "spread %.2f%% (max %.1f), age %.0fs (max %.0f)" % (p.spread_pct, cfg.max_spread_pct, p.quote_age_s, cfg.max_quote_age_s))
    # Timing window
    start = m.open_at + timedelta(minutes=cfg.entry_start_after_open_min)
    end = m.close_at - timedelta(minutes=cfg.entry_stop_before_close_min)
    in_window = m.is_open and start <= m.now <= end
    detail = "now %s window %s-%s" % (m.now.strftime("%H:%M"), start.strftime("%H:%M"), end.strftime("%H:%M"))
    if in_window and m.final_day:
        hh, mm = [int(x) for x in cfg.final_day_entry_cutoff_et.split(":")]
        cutoff = m.now.astimezone(ET).replace(hour=hh, minute=mm, second=0, microsecond=0)
        if m.now.astimezone(ET) > cutoff:
            in_window = False
            detail = "final day: no entries after %s ET" % cfg.final_day_entry_cutoff_et
    chk("WINDOW", in_window, detail if m.is_open else "market closed")

    hard_fail = [c for c in checks if not c.passed]
    if hard_fail:
        return _reject(checks, "; ".join("%s: %s" % (c.rule_id, c.detail) for c in hard_fail))

    # Sizing: min(entry size, room under cap, cash above reserve and open orders). R3 + R4.
    px = p.limit_price
    eq = a.equity
    target = cfg.entry_size_pct / 100.0 * eq
    held = a.positions.get(p.ticker, 0.0) + a.pending_by_ticker.get(p.ticker, 0.0)
    cap_room = cfg.position_cap_pct / 100.0 * eq - held
    cash_room = a.cash - cfg.cash_reserve_pct / 100.0 * eq - a.open_buy_notional
    notional = min(target, cap_room, cash_room)
    qty = int(math.floor(notional / px)) if px > 0 and notional > 0 else 0
    # R3 post-trade check on the actual order
    weight = (held + qty * px) / eq if eq > 0 else 1.0
    r3 = qty >= 1 and weight <= cfg.position_cap_pct / 100.0 + 1e-9
    chk("R3", r3 or cap_room >= px, "post-trade weight %.2f%% (cap %.1f%%)" % (weight * 100, cfg.position_cap_pct))
    r4 = cash_room >= px and qty >= 1
    chk("R4", cash_room >= px, "free cash after reserve and open orders: %.2f" % cash_room)
    if qty < 1:
        which = "R3" if cap_room < px else "R4"
        # make the failing rule explicit in the checks list
        checks[:] = [Check(c.rule_id, False if (c.rule_id == which) else c.passed, c.detail) for c in checks]
        return _reject(checks, "%s: no room for one share (cap room %.2f, cash room %.2f)" % (which, cap_room, cash_room))
    actual = qty * px
    action = "approve" if actual >= target - px else "resize"
    return Decision(action, qty, actual, "sized to %.2f%% of equity" % (actual / eq * 100), checks)


# --- R3 trims --------------------------------------------------------------
@dataclass(frozen=True)
class Trim:
    ticker: str
    qty: int
    reason: str


def cap_trim_plan(positions: Dict[str, Tuple[float, float]], equity: float, cfg: GateConfig) -> List[Trim]:
    """positions: ticker -> (qty, price). Trim anything at or above the trim trigger back to target weight."""
    if equity <= 0:
        return []
    trigger = min(cfg.trim_at_pct, cfg.position_cap_pct * 0.95) / 100.0
    target = min(cfg.entry_size_pct, cfg.position_cap_pct * 0.9) / 100.0
    plan = []
    for t, (qty, px) in positions.items():
        weight = qty * px / equity
        if weight >= trigger and px > 0:
            keep = int(math.floor(target * equity / px))
            sell = int(qty - keep)
            if sell > 0:
                plan.append(Trim(t, sell, "weight %.2f%% >= trim trigger %.2f%%" % (weight * 100, trigger * 100)))
    return plan


# --- R2 time stops ------------------------------------------------------------
def due_by_date(entry_date: date, trading_days: Sequence[date], n: int) -> date:
    """Entry day is day 1; the position must be gone by 15:45 ET on day n. Clipped to the last known day."""
    days = sorted(d for d in trading_days if d >= entry_date)
    if not days:
        return entry_date
    return days[min(n, len(days)) - 1]


def time_stop_positions(entries: Dict[str, date], now: datetime, trading_days: Sequence[date],
                        n: int, final_day: bool) -> List[str]:
    """Tickers to close at the 15:45 ET job (now is in ET). Final day flattens everything."""
    if final_day:
        return list(entries)
    today = now.astimezone(ET).date()
    out = []
    for t, entry in entries.items():
        if today >= due_by_date(entry, trading_days, n):
            out.append(t)
    return out
