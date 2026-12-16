"""In-memory fakes for the broker and store, used by executor and pipeline tests."""
from types import SimpleNamespace as NS


class FakeBroker:
    def __init__(self, fill_qty=None, cancel_lag=0, bid=100.0, ask=100.1):
        self.orders = {}
        self.calls = []
        self.fill_qty = fill_qty          # None = fill fully; int = partial fill of that many
        self.cancel_lag = cancel_lag      # polls before a cancel is visible
        self._pending_cancel = {}
        self.pos = {}                     # symbol -> qty
        self.bid, self.ask = bid, ask
        self.reject_next_sell = False
        self.n = 0

    # quotes
    def latest_quote(self, s):
        return NS(bid_price=self.bid, ask_price=self.ask, timestamp=None)

    # orders
    def _new(self, **kw):
        self.n += 1
        o = NS(id="o%d" % self.n, status="new", filled_qty=0, filled_avg_price=None, legs=[], order_class="simple", **kw)
        self.orders[o.id] = o
        return o

    def get_order_by_client_id(self, cid):
        return next((o for o in self.orders.values() if o.client_order_id == cid), None)

    def limit_buy(self, symbol, qty, limit_price, client_order_id):
        self.calls.append(("buy", symbol, qty, client_order_id))
        o = self._new(symbol=symbol, qty=qty, side="buy", limit_price=limit_price, client_order_id=client_order_id)
        fq = qty if self.fill_qty is None else min(self.fill_qty, qty)
        o.filled_qty, o.filled_avg_price = fq, limit_price
        o.status = "filled" if fq == qty else "partially_filled"
        self.pos[symbol] = self.pos.get(symbol, 0) + fq
        return o

    def oco_exit(self, symbol, qty, stop_price, take_profit_price, client_order_id):
        self.calls.append(("oco", symbol, qty, client_order_id))
        held = sum(o.qty for o in self.open_orders(symbol) if o.side == "sell")
        if held + qty > self.pos.get(symbol, 0):
            raise RuntimeError("insufficient qty available")
        o = self._new(symbol=symbol, qty=qty, side="sell", client_order_id=client_order_id,
                      stop_price=stop_price, limit_price=take_profit_price)
        o.order_class = "oco"
        return o

    def limit_sell(self, symbol, qty, limit_price, client_order_id, extended_hours=False):
        self.calls.append(("sell", symbol, qty, client_order_id))
        held = sum(o.qty for o in self.open_orders(symbol) if o.side == "sell")
        if held + qty > self.pos.get(symbol, 0):
            raise RuntimeError("insufficient qty available (held_for_orders)")
        o = self._new(symbol=symbol, qty=qty, side="sell", limit_price=limit_price, client_order_id=client_order_id)
        if self.reject_next_sell:
            self.reject_next_sell = False
            o.status = "new"           # sits unfilled
            return o
        o.filled_qty, o.filled_avg_price, o.status = qty, limit_price, "filled"
        self.pos[symbol] -= qty
        return o

    def open_orders(self, symbol=None):
        out = []
        for o in self.orders.values():
            if o.status in ("new", "accepted", "partially_filled") and (symbol is None or o.symbol == symbol):
                if o.id in self._pending_cancel:
                    continue
                out.append(o)
        # cancelled-but-lagging orders still show as open until lag elapses
        for oid, left in list(self._pending_cancel.items()):
            o = self.orders[oid]
            if left > 0 and (symbol is None or o.symbol == symbol):
                out.append(o)
                self._pending_cancel[oid] = left - 1
            else:
                o.status = "canceled"
                del self._pending_cancel[oid]
        return out

    def cancel_order(self, oid):
        self.calls.append(("cancel", oid))
        self._pending_cancel[oid] = self.cancel_lag

    def get_order(self, oid):
        return self.orders[oid]

    def positions(self):
        return [NS(symbol=s, qty=q, avg_entry_price=100.0, current_price=self.bid, market_value=q * self.bid)
                for s, q in self.pos.items() if q > 0]


class FakeStore:
    def __init__(self):
        self.trades = {}
        self.n = 0
        self.events = []

    def open_trade(self, **kw):
        self.n += 1
        self.trades[self.n] = dict(id=self.n, closed_at=None, **kw)
        return self.n

    def close_trade(self, trade_id, exit_px, exit_reason, exit_order_id, closed_at):
        self.trades[trade_id].update(exit_px=exit_px, exit_reason=exit_reason, exit_order_id=exit_order_id,
                                     closed_at=closed_at)

    def open_trades(self):
        return [t for t in self.trades.values() if t["closed_at"] is None]

    def log(self, kind, **kw):
        self.events.append((kind, kw))
