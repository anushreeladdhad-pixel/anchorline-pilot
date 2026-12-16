"""Randomised stress test of the risk gate: whatever the inputs, an approved order must never break the hard rules."""
import random
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from risk.gate import AccountState, GateConfig, MarketContext, Proposal, evaluate

ET = ZoneInfo("America/New_York")
CFG = GateConfig()


def test_gate_never_approves_a_rule_break():
    rnd = random.Random(20261216)
    approved = 0
    for _ in range(500_000):
        equity = rnd.uniform(1_000, 500_000)
        cash = rnd.uniform(-5_000, equity * 1.2)
        tick = rnd.choice(["AAPL", "MSFT", "NVDA", "XYZ"])
        held = {t: rnd.uniform(0, equity * 0.2) for t in ["AAPL", "MSFT", "NVDA"] if rnd.random() < 0.6}
        pend = {t: rnd.uniform(0, equity * 0.05) for t in ["AAPL", "XYZ"] if rnd.random() < 0.3}
        acct = AccountState(equity=equity, cash=cash, open_buy_notional=sum(pend.values()) * rnd.choice([0, 1]),
                            positions=held, pending_by_ticker=pend, is_paper=rnd.random() > 0.02)
        price = rnd.uniform(0.5, 2_000)
        p = Proposal(signal_id=1, ticker=tick, news_item_id=1, news_url=rnd.choice([None, "", "https://x.test/a"]),
                     news_published_at=datetime(2026, 12, 15, 13, 0, tzinfo=timezone.utc), news_source="SEC EDGAR",
                     score=rnd.uniform(-1, 1), direction=rnd.choice(["positive", "negative", "neutral"]),
                     limit_price=price, last_price=price * rnd.uniform(0.9, 1.1), avg_volume=rnd.uniform(0, 5e7),
                     gap_pct=rnd.uniform(-20, 20), spread_pct=rnd.uniform(0, 5), quote_age_s=rnd.uniform(0, 600),
                     instruction_conflict=rnd.random() < 0.05)
        hh, mm = rnd.randint(7, 17), rnd.randint(0, 59)
        now = datetime(2026, 12, rnd.randint(14, 18), hh, mm, tzinfo=ET)
        m = MarketContext(now=now, open_at=now.replace(hour=9, minute=30), close_at=now.replace(hour=16, minute=0),
                          is_open=rnd.random() > 0.1, final_day=rnd.random() < 0.2)
        d = evaluate(p, acct, CFG, m)
        assert d.action in ("approve", "resize", "reject")
        if d.action == "reject":
            assert d.qty == 0
            continue
        approved += 1
        assert d.qty >= 1 and d.notional > 0
        assert acct.is_paper, "approved on a non-paper account"
        assert p.direction == "positive", "approved a non-long trade"
        assert p.news_url, "approved without a news link"
        assert not p.instruction_conflict
        assert m.is_open
        total = held.get(tick, 0) + pend.get(tick, 0) + d.notional
        assert total <= CFG.position_cap_pct / 100 * equity + 1e-6, "position cap broken"
        assert cash - acct.open_buy_notional - d.notional >= -1e-6, "cash would go negative"
    assert approved > 50, "fuzz never exercised the approve path"
