"""Alpaca paper-only broker wrapper (R9, R4 account setup, read-only sync).

Milestone 1 deliberately contains NO order placement. Orders come in Milestone 2,
after the risk gate and its tests exist, and only through the gate.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Any, List, Optional

from alpaca.trading.client import TradingClient
from alpaca.trading.enums import QueryOrderStatus
from alpaca.trading.requests import GetCalendarRequest, GetOrdersRequest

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
    def __init__(self, key: str, secret: str, client: Optional[TradingClient] = None):
        if not key or not secret:
            raise ValueError("Alpaca paper key and secret are required")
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
