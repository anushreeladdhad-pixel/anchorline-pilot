from datetime import datetime, timezone

import pytest

from execution.executor import ExitBlocked, Executor
from tests.fakes import FakeBroker, FakeStore

UTC = timezone.utc


def make(broker=None, **kw):
    b = broker or FakeBroker(**kw)
    s = FakeStore()
    ex = Executor(b, s, sleep=lambda _s: None, poll_attempts=5)
    return b, s, ex


def test_entry_places_deterministic_limit_buy_then_gtc_oco_for_filled_qty():
    b, s, ex = make()
    tid = ex.enter(signal_id=7, ticker="AAPL", qty=60, limit_price=100.3, stop_pct=-4, take_profit_pct=8,
                   due_by=datetime(2026, 12, 17, tzinfo=UTC))
    assert tid == 1
    assert ("buy", "AAPL", 60, "sig7-buy") in b.calls
    assert ("oco", "AAPL", 60, "sig7-oco") in b.calls
    t = s.trades[1]
    assert t["qty"] == 60 and t["signal_id"] == 7 and t["entry_px"] == 100.3


def test_retry_cannot_double_buy():
    b, s, ex = make()
    ex.enter(signal_id=7, ticker="AAPL", qty=60, limit_price=100.3, stop_pct=-4, take_profit_pct=8,
             due_by=datetime(2026, 12, 17, tzinfo=UTC))
    ex.enter(signal_id=7, ticker="AAPL", qty=60, limit_price=100.3, stop_pct=-4, take_profit_pct=8,
             due_by=datetime(2026, 12, 17, tzinfo=UTC))
    assert len([c for c in b.calls if c[0] == "buy"]) == 1
    assert b.pos["AAPL"] == 60


def test_partial_fill_protects_only_filled_shares():
    b, s, ex = make(fill_qty=25)
    ex.enter(signal_id=1, ticker="MSFT", qty=60, limit_price=100.0, stop_pct=-4, take_profit_pct=8,
             due_by=datetime(2026, 12, 17, tzinfo=UTC))
    assert ("oco", "MSFT", 25, "sig1-oco") in b.calls
    assert s.trades[1]["qty"] == 25


def test_exit_cancels_protection_confirms_then_sells():
    b, s, ex = make(cancel_lag=2)
    tid = ex.enter(signal_id=1, ticker="AAPL", qty=60, limit_price=100.0, stop_pct=-4, take_profit_pct=8,
                   due_by=datetime(2026, 12, 17, tzinfo=UTC))
    ex.exit_position(tid, "AAPL", reason="time_stop")
    kinds = [c[0] for c in b.calls]
    assert kinds.index("cancel") < kinds.index("sell")
    assert b.pos["AAPL"] == 0
    assert s.trades[tid]["exit_reason"] == "time_stop" and s.trades[tid]["closed_at"] is not None


def test_exit_raises_if_cancel_never_confirms():
    b, s, ex = make(cancel_lag=999)
    tid = ex.enter(signal_id=1, ticker="AAPL", qty=60, limit_price=100.0, stop_pct=-4, take_profit_pct=8,
                   due_by=datetime(2026, 12, 17, tzinfo=UTC))
    with pytest.raises(ExitBlocked):
        ex.exit_position(tid, "AAPL", reason="time_stop")
    assert not [c for c in b.calls if c[0] == "sell"]


def test_trim_sells_part_and_reprotects_remainder():
    b, s, ex = make()
    tid = ex.enter(signal_id=1, ticker="AAPL", qty=96, limit_price=100.0, stop_pct=-4, take_profit_pct=8,
                   due_by=datetime(2026, 12, 17, tzinfo=UTC))
    ex.exit_position(tid, "AAPL", reason="cap_trim", qty=36, stop_pct=-4, take_profit_pct=8)
    assert b.pos["AAPL"] == 60
    assert [c for c in b.calls if c[0] == "oco"][-1][2] == 60
    assert s.trades[tid]["closed_at"] is None  # trade stays open for the remainder


def test_unfilled_exit_is_repriced_wider():
    b, s, ex = make()
    tid = ex.enter(signal_id=1, ticker="AAPL", qty=10, limit_price=100.0, stop_pct=-4, take_profit_pct=8,
                   due_by=datetime(2026, 12, 17, tzinfo=UTC))
    b.reject_next_sell = True  # first attempt sits unfilled
    ex.exit_position(tid, "AAPL", reason="time_stop")
    sells = [c for c in b.calls if c[0] == "sell"]
    assert len(sells) == 2 and sells[0][3] != sells[1][3]
    assert b.pos["AAPL"] == 0


def test_protect_missing_places_oco_for_unprotected_position():
    b, s, ex = make()
    b.pos["AAPL"] = 40
    ex.protect("AAPL", 40, entry_px=100.0, stop_pct=-4, take_profit_pct=8, cid="rec-AAPL-1")
    assert ("oco", "AAPL", 40, "rec-AAPL-1") in b.calls
