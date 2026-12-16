"""Risk gate tests (written first). One or more per rule R1-R10 from the PRD."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from risk.gate import (
    AccountState, GateConfig, MarketContext, Proposal,
    cap_trim_plan, due_by_date, evaluate, time_stop_positions,
)

ET = ZoneInfo("America/New_York")
UTC = timezone.utc


def ctx(hour=11, minute=0, day=(2026, 12, 15), final_day=False):
    d = datetime(day[0], day[1], day[2], hour, minute, tzinfo=ET)
    open_ = datetime(day[0], day[1], day[2], 9, 30, tzinfo=ET)
    close = datetime(day[0], day[1], day[2], 16, 0, tzinfo=ET)
    return MarketContext(now=d, open_at=open_, close_at=close, is_open=True, final_day=final_day)


def prop(**kw):
    base = dict(
        signal_id=1, ticker="AAPL", news_item_id=10, news_url="https://example.com/a",
        news_published_at=datetime(2026, 12, 15, 13, 0, tzinfo=UTC), news_source="SEC EDGAR",
        score=0.40, direction="positive", limit_price=100.0, last_price=99.7, avg_volume=5_000_000,
        gap_pct=1.0, spread_pct=0.2, quote_age_s=5.0, instruction_conflict=False,
    )
    base.update(kw)
    return Proposal(**base)


def acct(**kw):
    base = dict(equity=100_000.0, cash=100_000.0, open_buy_notional=0.0, positions={}, is_paper=True)
    base.update(kw)
    return AccountState(**base)


CFG = GateConfig()


def failed(decision):
    return {c.rule_id for c in decision.checks if not c.passed}


# R1 ---------------------------------------------------------------------
@pytest.mark.parametrize("field,value", [
    ("news_item_id", None), ("news_url", ""), ("news_published_at", None), ("news_source", ""),
])
def test_r1_rejects_proposal_without_news_reference(field, value):
    d = evaluate(prop(**{field: value}), acct(), CFG, ctx())
    assert d.action == "reject" and "R1" in failed(d)


def test_r1_passes_with_news_reference():
    d = evaluate(prop(), acct(), CFG, ctx())
    assert d.action in ("approve", "resize")
    assert any(c.rule_id == "R1" and c.passed for c in d.checks)


# R3 + sizing -------------------------------------------------------------
def test_entry_sized_to_six_percent_of_equity():
    d = evaluate(prop(), acct(), CFG, ctx())
    assert d.action == "approve" and d.qty == 60  # 6% of 100k at $100


def test_r3_post_trade_weight_never_exceeds_cap():
    held = {"AAPL": 8_000.0}  # already 8%
    d = evaluate(prop(), acct(positions=held), CFG, ctx())
    assert d.action == "resize"
    assert (8_000 + d.qty * 100.0) / 100_000 <= 0.10 + 1e-9
    assert d.qty == 20


def test_r3_rejects_when_no_room_under_cap():
    d = evaluate(prop(), acct(positions={"AAPL": 10_000.0}), CFG, ctx())
    assert d.action == "reject" and "R3" in failed(d)


def test_r3_pending_buy_counts_toward_cap():
    d = evaluate(prop(), acct(pending_by_ticker={"AAPL": 9_950.0}), CFG, ctx())
    assert d.action == "reject"


def test_cap_trim_intraday_spike_trims_before_10_percent():
    # Position ran from 6% to 9.6% of equity: trim.
    plan = cap_trim_plan({"AAPL": (96, 100.0)}, equity=100_000.0, cfg=CFG)
    assert plan and plan[0].ticker == "AAPL"
    remaining = (96 - plan[0].qty) * 100.0 / 100_000.0
    assert remaining <= 0.06 + 1e-9


def test_cap_trim_not_triggered_below_threshold():
    assert cap_trim_plan({"AAPL": (90, 100.0)}, equity=100_000.0, cfg=CFG) == []


def test_cap_trim_overnight_gap_fixture():
    # 6% position gaps up 60% overnight: 9.6% -> trim at the 04:00 check.
    plan = cap_trim_plan({"XYZ": (60, 160.0)}, equity=100_000.0, cfg=CFG)
    assert plan and plan[0].qty > 0


# R4 ----------------------------------------------------------------------
def test_r4_never_overspends_cash_reserve():
    d = evaluate(prop(), acct(cash=10_000.0), CFG, ctx())  # reserve 10% of 100k = 10k, nothing free
    assert d.action == "reject" and "R4" in failed(d)


def test_r4_resizes_to_available_cash():
    d = evaluate(prop(), acct(cash=13_000.0), CFG, ctx())  # 3k free above the reserve
    assert d.action == "resize" and d.qty * 100.0 <= 3_000.0


def test_r4_open_order_notional_is_reserved():
    d = evaluate(prop(), acct(cash=13_000.0, open_buy_notional=3_000.0), CFG, ctx())
    assert d.action == "reject"


def test_r4_concurrent_orders_cannot_overspend():
    cash, pending, total = 20_000.0, 0.0, 0.0
    for i in range(6):
        d = evaluate(prop(ticker="T%d" % i, signal_id=i), acct(cash=cash, open_buy_notional=pending), CFG, ctx())
        if d.action != "reject":
            pending += d.qty * 100.0
            total += d.qty * 100.0
    assert total <= 20_000.0 - 10_000.0  # never dips into the 10% reserve


# R6 ----------------------------------------------------------------------
def test_r6_low_score_is_rejected_with_reason():
    d = evaluate(prop(score=0.05), acct(), CFG, ctx())
    assert d.action == "reject" and "R6" in failed(d) and "score" in d.reason


def test_r6_quota_cannot_lower_threshold_below_floor():
    cfg = GateConfig(min_score=0.01, score_floor=0.25)
    assert evaluate(prop(score=0.20), acct(), cfg, ctx()).action == "reject"
    assert evaluate(prop(score=0.26), acct(), cfg, ctx()).action != "reject"


# Direction, universe, gap, quote quality ----------------------------------
def test_long_only_rejects_negative_direction():
    assert evaluate(prop(direction="negative"), acct(), CFG, ctx()).action == "reject"


@pytest.mark.parametrize("kw", [dict(limit_price=4.9, last_price=4.9), dict(avg_volume=900_000)])
def test_universe_filter(kw):
    assert evaluate(prop(**kw), acct(), CFG, ctx()).action == "reject"


def test_gap_filter_skips_if_already_moved_over_8_percent():
    assert evaluate(prop(gap_pct=8.5), acct(), CFG, ctx()).action == "reject"


def test_wide_spread_and_stale_quote_skip():
    assert evaluate(prop(spread_pct=1.5), acct(), CFG, ctx()).action == "reject"
    assert evaluate(prop(quote_age_s=90), acct(), CFG, ctx()).action == "reject"


def test_instruction_conflict_rejected():
    assert evaluate(prop(instruction_conflict=True), acct(), CFG, ctx()).action == "reject"


# Timing windows ------------------------------------------------------------
def test_no_entry_in_first_15_minutes_or_last_30():
    assert evaluate(prop(), acct(), CFG, ctx(9, 40)).action == "reject"
    assert evaluate(prop(), acct(), CFG, ctx(9, 45)).action == "approve"
    assert evaluate(prop(), acct(), CFG, ctx(15, 30)).action == "approve"
    assert evaluate(prop(), acct(), CFG, ctx(15, 31)).action == "reject"


def test_final_day_no_entries_after_1pm_et():
    assert evaluate(prop(), acct(), CFG, ctx(13, 1, day=(2026, 12, 18), final_day=True)).action == "reject"
    assert evaluate(prop(), acct(), CFG, ctx(12, 59, day=(2026, 12, 18), final_day=True)).action == "approve"


def test_market_closed_rejects():
    c = ctx()
    c = MarketContext(now=c.now, open_at=c.open_at, close_at=c.close_at, is_open=False, final_day=False)
    assert evaluate(prop(), acct(), CFG, c).action == "reject"


# R9 -----------------------------------------------------------------------
def test_r9_non_paper_account_rejected():
    d = evaluate(prop(), acct(is_paper=False), CFG, ctx())
    assert d.action == "reject" and "R9" in failed(d)


# R10 ----------------------------------------------------------------------
def test_r10_cap_change_to_5_percent_sizes_next_order_to_5_or_less():
    cfg = GateConfig.from_settings({"position_cap_pct": 5})
    d = evaluate(prop(), acct(), cfg, ctx())
    assert d.qty * 100.0 / 100_000.0 <= 0.05 + 1e-9 and d.qty > 0


def test_r10_paused_rejects_and_exclusions_apply():
    assert evaluate(prop(), acct(), GateConfig.from_settings({"paused": True}), ctx()).action == "reject"
    cfg = GateConfig.from_settings({"excluded_tickers": ["AAPL"]})
    assert evaluate(prop(), acct(), cfg, ctx()).action == "reject"


def test_r10_unknown_keys_are_ignored_and_safe():
    cfg = GateConfig.from_settings({"nonsense": 1, "position_cap_pct": 50})
    assert cfg.position_cap_pct == 10.0  # cannot be loosened above the pilot hard limit


# R2 -----------------------------------------------------------------------
DAYS = [date(2026, 12, d) for d in (14, 15, 16, 17, 18)]


def test_r2_due_by_counts_entry_day_as_day_one():
    assert due_by_date(date(2026, 12, 14), DAYS, 3) == date(2026, 12, 16)  # Mon entry -> Wed
    assert due_by_date(date(2026, 12, 17), DAYS, 3) == date(2026, 12, 18)  # clipped at window end


def test_r2_time_stop_closes_monday_entry_by_wednesday_1545():
    pos = {"AAPL": date(2026, 12, 14)}
    wed_1545 = datetime(2026, 12, 16, 15, 45, tzinfo=ET)
    assert time_stop_positions(pos, wed_1545, DAYS, 3, final_day=False) == ["AAPL"]
    tue = datetime(2026, 12, 15, 15, 45, tzinfo=ET)
    assert time_stop_positions(pos, tue, DAYS, 3, final_day=False) == []


def test_final_day_flattens_everything():
    pos = {"A": date(2026, 12, 18), "B": date(2026, 12, 17)}
    fri = datetime(2026, 12, 18, 15, 45, tzinfo=ET)
    assert sorted(time_stop_positions(pos, fri, DAYS, 3, final_day=True)) == ["A", "B"]


# Every decision records the checks it ran (proof for risk_checks) ------------
def test_every_decision_records_all_rule_checks():
    d = evaluate(prop(), acct(), CFG, ctx())
    assert {"R1", "R3", "R4", "R6", "R9", "R10"} <= {c.rule_id for c in d.checks}
