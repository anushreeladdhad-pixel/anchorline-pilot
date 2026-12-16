"""Alpaca paper-only broker wrapper (R9, R4 account setup, sync, order primitives).

Order primitives live here but are only ever called from execution.executor, which only acts on
decisions returned by risk.gate. The LLM modules never import this file.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, List, Optional

from alpaca.trading.client import TradingClient
from alpaca.data.enums import DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, StockLatestQuoteRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.enums import OrderClass, OrderSide, QueryOrderStatus, TimeInForce
from alpaca.trading.requests import (
    GetAssetsRequest, GetCalendarRequest, GetOrdersRequest, LimitOrderRequest, StopLossRequest, TakeProfitRequest,
)

from app.config import ALPACA_PAPER_BASE_URL

log = logging.getLogger(__name__)


class NotPaperAccountError(RuntimeError):
    """Raised at startup if anything suggests the account or endpoint is not paper."""


@dataclass
class BrokerSnapshot:
    equity: float
    cash: float
    positions: List[Any]
    open_orders: List[Any]


class Broker:
    def __init__(self, key: str, secret: str, client: Optional[TradingClient] = None,
                 data_client: Optional[StockHistoricalDataClient] = None):
        if not key or not secret:
            raise ValueError("Alpaca paper key and secret are required")
        self._data = data_client or StockHistoricalDataClient(key, secret)
        # paper=True and no url_override: alpaca-py then uses paper-api.alpaca.markets.
        self.client = client or TradingClient(key, secret, paper=True)

    # --- R9 -----------------------------------------------------------------
    def assert_paper(self) -> Any:
        """Fail hard unless endpoint and account are both paper. Returns the account."""
        raw = getattr(self.client, "_base_url", "")
        base = str(getattr(raw, "value", raw))  # alpaca-py stores a BaseURL enum
        if base.rstrip("/") != ALPACA_PAPER_BASE_URL:
            raise NotPaperAccountError("client base URL is %r, expected %s" % (base, ALPACA_PAPER_BASE_URL))
        account = self.client.get_account()
        number = str(getattr(account, "account_number", ""))
        # Paper account numbers start with "PA". Confirm with real keys (see DECISIONS.md).
        if not number.startswith("PA"):
            raise NotPaperAccountError("account number %r does not look like a paper account" % number)
        return account

    # --- R4: long only, no margin ------------------------------------------
    def configure_account(self) -> Any:
        cfg = self.client.get_account_configurations()
        if cfg.max_margin_multiplier != "1" or not cfg.no_shorting:
            # set_account_configurations sends the whole model, so modify a copy of the current one.
            cfg = self.client.set_account_configurations(
                cfg.model_copy(update={"max_margin_multiplier": "1", "no_shorting": True})
            )
        if cfg.max_margin_multiplier != "1" or not cfg.no_shorting:
            raise RuntimeError("Account configuration did not take: %r" % cfg)
        return cfg

    # --- clock and calendar (never hardcode hours) -------------------------
    def clock(self) -> Any:
        return self.client.get_clock()

    def market_days(self, start: date, end: date) -> List[Any]:
        return self.client.get_calendar(GetCalendarRequest(start=start, end=end))

    # --- read-only sync (Alpaca is the source of truth) --------------------
    def snapshot(self) -> BrokerSnapshot:
        account = self.client.get_account()
        positions = self.client.get_all_positions()
        orders = self.client.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, limit=500, nested=True))
        return BrokerSnapshot(
            equity=float(account.equity),
            cash=float(account.cash),
            positions=list(positions),
            open_orders=list(orders),
        )

    # --- market data (free plan: IEX real time; volume from delayed SIP) -----
    def latest_quote(self, symbol: str) -> Any:
        q = self._data.get_stock_latest_quote(StockLatestQuoteRequest(symbol_or_symbols=symbol, feed=DataFeed.IEX))
        return q[symbol]

    def avg_volume_20d(self, symbol: str) -> float:
        """20-day average volume from delayed SIP bars (end >= 15 min old). IEX volume would be far too low."""
        end = datetime.now(timezone.utc) - timedelta(minutes=20)
        bars = self._data.get_stock_bars(StockBarsRequest(
            symbol_or_symbols=symbol, timeframe=TimeFrame.Day, start=end - timedelta(days=40), end=end,
            feed=DataFeed.SIP, limit=30))
        rows = bars.data.get(symbol, [])[-20:]
        return sum(b.volume for b in rows) / len(rows) if rows else 0.0

    def day_bars_close(self, symbol: str, start: datetime, end: datetime) -> List[Any]:
        bars = self._data.get_stock_bars(StockBarsRequest(
            symbol_or_symbols=symbol, timeframe=TimeFrame.Day, start=start, end=end, feed=DataFeed.SIP))
        return bars.data.get(symbol, [])

    def price_at(self, symbol: str, when: datetime) -> Optional[float]:
        """Price shortly after news publication: first 1-minute IEX bar at/after `when`, else prior daily close."""
        start = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
        try:
            bars = self._data.get_stock_bars(StockBarsRequest(
                symbol_or_symbols=symbol, timeframe=TimeFrame.Minute, start=start, end=start + timedelta(hours=6),
                feed=DataFeed.IEX, limit=1)).data.get(symbol, [])
            if bars:
                return float(bars[0].open)
            end = datetime.now(timezone.utc) - timedelta(minutes=20)
            daily = self._data.get_stock_bars(StockBarsRequest(
                symbol_or_symbols=symbol, timeframe=TimeFrame.Day, start=start - timedelta(days=7), end=min(start, end),
                feed=DataFeed.SIP)).data.get(symbol, [])
            return float(daily[-1].close) if daily else None
        except Exception:
            return None

    def asset(self, symbol: str) -> Any:
        return self.client.get_asset(symbol)

    # --- orders (never called except via execution.executor) ----------------
    def limit_buy(self, symbol: str, qty: int, limit_price: float, client_order_id: str) -> Any:
        return self.client.submit_order(LimitOrderRequest(
            symbol=symbol, qty=qty, side=OrderSide.BUY, time_in_force=TimeInForce.DAY,
            limit_price=round(limit_price, 2), client_order_id=client_order_id))

    def limit_sell(self, symbol: str, qty: int, limit_price: float, client_order_id: str,
                   extended_hours: bool = False) -> Any:
        return self.client.submit_order(LimitOrderRequest(
            symbol=symbol, qty=qty, side=OrderSide.SELL, time_in_force=TimeInForce.DAY,
            limit_price=round(limit_price, 2), client_order_id=client_order_id, extended_hours=extended_hours))

    def oco_exit(self, symbol: str, qty: int, stop_price: float, take_profit_price: float, client_order_id: str) -> Any:
        """GTC one-cancels-other protection on an existing long position (stop and target)."""
        return self.client.submit_order(LimitOrderRequest(
            symbol=symbol, qty=qty, side=OrderSide.SELL, time_in_force=TimeInForce.GTC,
            order_class=OrderClass.OCO, client_order_id=client_order_id,
            take_profit=TakeProfitRequest(limit_price=round(take_profit_price, 2)),
            stop_loss=StopLossRequest(stop_price=round(stop_price, 2))))

    def get_order(self, order_id: str) -> Any:
        return self.client.get_order_by_id(order_id)

    def get_order_by_client_id(self, cid: str) -> Optional[Any]:
        try:
            return self.client.get_order_by_client_id(cid)
        except Exception:
            return None

    def cancel_order(self, order_id: str) -> None:
        self.client.cancel_order_by_id(order_id)

    def open_orders(self, symbol: Optional[str] = None) -> List[Any]:
        req = GetOrdersRequest(status=QueryOrderStatus.OPEN, limit=500, nested=True,
                               symbols=[symbol] if symbol else None)
        return list(self.client.get_orders(req))

    def closed_orders(self, symbol: str, after: datetime) -> List[Any]:
        req = GetOrdersRequest(status=QueryOrderStatus.CLOSED, limit=100, after=after, symbols=[symbol], nested=True)
        return list(self.client.get_orders(req))

    def positions(self) -> List[Any]:
        return list(self.client.get_all_positions())

    def assets(self) -> List[Any]:
        """Active US equities. Raw JSON on purpose: alpaca-py's enums reject new exchanges (e.g. TXSE) and the
        whole list fails to parse. OTC symbols are excluded here (F2 universe)."""
        from types import SimpleNamespace
        rows = self.client.get("/assets", {"status": "active", "asset_class": "us_equity"})
        return [SimpleNamespace(symbol=r["symbol"], name=r.get("name") or "", tradable=bool(r.get("tradable")),
                                exchange=r.get("exchange", ""))
                for r in rows if r.get("exchange") != "OTC" and r.get("tradable")]
