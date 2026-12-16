"""F5/F6: order execution. Acts only on gate decisions; one order at a time (R4 lock).

Exit routine (every exit or trim): cancel open stop/target orders, confirm they are gone, sell,
then re-protect any shares left. Alpaca reserves shares for open sell orders, so skipping the
cancel step makes the sell fail with 'insufficient qty available'.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)

SLIPPAGE_LADDER = (0.005, 0.01, 0.02)  # limit below bid for exits; widen if unfilled


class ExitBlocked(RuntimeError):
    """Protective orders would not cancel, so the sell cannot be placed yet."""


def _status(o: Any) -> str:
    s = getattr(o, "status", "")
    return str(getattr(s, "value", s)).lower()


class Executor:
    def __init__(self, broker, store, sleep: Callable[[float], None] = time.sleep,
                 poll_attempts: int = 30, poll_secs: float = 1.0):
        self.broker, self.store = broker, store
        self._sleep, self._attempts, self._poll = sleep, poll_attempts, poll_secs
        self.lock = threading.Lock()   # one order at a time through the gate (R4)

    # -- helpers ------------------------------------------------------------
    def _wait(self, cond: Callable[[], bool]) -> bool:
        for _ in range(self._attempts):
            if cond():
                return True
            self._sleep(self._poll)
        return cond()

    def _once(self, cid: str, submit: Callable[[], Any]) -> Any:
        """Deterministic client_order_id: if it already exists at Alpaca, reuse it (no double order)."""
        existing = self.broker.get_order_by_client_id(cid)
        if existing is not None:
            return existing
        return submit()

    # -- entry -----------------------------------------------------------------
    def enter(self, signal_id: int, ticker: str, qty: int, limit_price: float, stop_pct: float,
              take_profit_pct: float, due_by: datetime) -> Optional[int]:
        with self.lock:
            cid = "sig%d-buy" % signal_id
            order = self._once(cid, lambda: self.broker.limit_buy(ticker, qty, limit_price, cid))
            oid = str(order.id)
            self._wait(lambda: _status(self.broker.get_order(oid)) in ("filled", "canceled", "expired", "rejected"))
            order = self.broker.get_order(oid)
            if _status(order) not in ("filled", "canceled", "expired", "rejected"):
                self.broker.cancel_order(oid)           # leave no dangling buy; keep whatever filled
                self._wait(lambda: _status(self.broker.get_order(oid)) in ("filled", "canceled", "expired", "rejected"))
                order = self.broker.get_order(oid)
            filled = int(float(order.filled_qty or 0))
            if filled < 1:
                self.store.log("entry_unfilled", signal_id=signal_id, ticker=ticker, status=_status(order))
                return None
            px = float(order.filled_avg_price or limit_price)
            tid = self.store.open_trade(signal_id=signal_id, ticker=ticker, entry_order_id=oid, qty=filled,
                                        entry_px=px, opened_at=datetime.now(timezone.utc), due_by=due_by)
            self.protect(ticker, filled, px, stop_pct, take_profit_pct, cid="sig%d-oco" % signal_id)
            return tid

    def protect(self, ticker: str, qty: int, entry_px: float, stop_pct: float, take_profit_pct: float, cid: str) -> Any:
        stop = entry_px * (1 + stop_pct / 100.0)
        target = entry_px * (1 + take_profit_pct / 100.0)
        return self._once(cid, lambda: self.broker.oco_exit(ticker, qty, stop, target, cid))

    # -- exits and trims ------------------------------------------------------
    def exit_position(self, trade_id: int, ticker: str, reason: str, qty: Optional[int] = None,
                      stop_pct: float = -4.0, take_profit_pct: float = 8.0, extended_hours: bool = False) -> int:
        with self.lock:
            # 1. cancel open protection, 2. confirm it is gone
            for o in self.broker.open_orders(ticker):
                try:
                    self.broker.cancel_order(str(o.id))
                except Exception as exc:  # already filled or cancelled
                    log.warning("cancel %s: %s", o.id, exc)
            if not self._wait(lambda: not [o for o in self.broker.open_orders(ticker) if getattr(o, "side", "") in ("sell", "OrderSide.SELL") or "sell" in str(getattr(o, "side", "")).lower()]):
                raise ExitBlocked("protective orders on %s did not cancel in time" % ticker)

            held = sum(int(float(p.qty)) for p in self.broker.positions() if p.symbol == ticker)
            to_sell = min(qty or held, held)
            sold, proceeds = 0, 0.0
            if to_sell > 0:
                for attempt, slip in enumerate(SLIPPAGE_LADDER, start=1):
                    q = self.broker.latest_quote(ticker)
                    bid = float(q.bid_price or 0) or float(q.ask_price)
                    cid = "t%d-x%d-%s" % (trade_id, attempt, reason)
                    order = self._once(cid, lambda: self.broker.limit_sell(
                        ticker, to_sell - sold, bid * (1 - slip), cid, extended_hours=extended_hours))
                    oid = str(order.id)
                    self._wait(lambda: _status(self.broker.get_order(oid)) in ("filled", "canceled", "expired", "rejected"))
                    order = self.broker.get_order(oid)
                    if _status(order) not in ("filled", "canceled", "expired", "rejected"):
                        self.broker.cancel_order(oid)
                        self._wait(lambda: _status(self.broker.get_order(oid)) in ("filled", "canceled", "expired", "rejected"))
                        order = self.broker.get_order(oid)
                    f = int(float(order.filled_qty or 0))
                    if f:
                        sold += f
                        proceeds += f * float(order.filled_avg_price or bid)
                    if sold >= to_sell:
                        break
            remaining = held - sold
            if remaining > 0:
                # re-protect what is left (skipped silently in extended hours: OCO needs regular hours)
                try:
                    trade = next(t for t in self.store.open_trades() if t["id"] == trade_id)
                    self.protect(ticker, remaining, float(trade["entry_px"]), stop_pct, take_profit_pct,
                                 cid="t%d-re%d" % (trade_id, remaining))
                except Exception as exc:
                    log.error("re-protect %s failed: %s", ticker, exc)
                    self.store.log("reprotect_failed", ticker=ticker, error=str(exc))
            if remaining <= 0 and sold > 0:
                self.store.close_trade(trade_id, exit_px=proceeds / sold, exit_reason=reason,
                                       exit_order_id=oid, closed_at=datetime.now(timezone.utc))
            return sold
