import pytest

from learning.trust import beta_update, classify_outcome, excess_return, run_shadow_scoring


def test_wrong_only_when_excess_goes_against_prediction_by_more_than_1pct():
    assert classify_outcome(stock_ret=3.0, spy_ret=0.5) == "right"
    assert classify_outcome(stock_ret=-0.5, spy_ret=0.2) == "right"      # excess -0.7, inside the 1% band
    assert classify_outcome(stock_ret=-2.0, spy_ret=0.0) == "wrong"
    assert classify_outcome(stock_ret=1.0, spy_ret=3.0) == "wrong"       # lagged the market by 2%


def test_beta_update_single_and_double_weight():
    assert beta_update(6, 4, "right") == (7, 4)
    assert beta_update(6, 4, "wrong") == (6, 5)
    assert beta_update(6, 4, "right", weight=2) == (8, 4)
    assert beta_update(6, 4, "wrong", weight=2) == (6, 6)


def test_excess_return():
    assert excess_return(110, 100, 1.0) == pytest.approx(9.0)


class LStore:
    def __init__(self):
        self.src = {1: [6.0, 4.0]}
        self.updates, self.outcomes = [], {}
        self.todo = [dict(signal_id=1, source_id=1, ticker="ACME", traded=False, direction="positive", base=100.0, spy_base=400.0),
                     dict(signal_id=2, source_id=1, ticker="BAD", traded=True, direction="positive", base=100.0, spy_base=400.0)]

    def signals_needing_outcome(self, horizon): return self.todo
    def source_params(self, sid): return tuple(self.src[sid])
    def set_outcome(self, sid, horizon, ret): self.outcomes[(sid, horizon)] = ret
    def apply_trust(self, source_id, signal_id, outcome, a0, a1, b0, b1, weight):
        self.src[source_id] = [a1, b1]
        self.updates.append((signal_id, outcome, weight))


def test_shadow_scoring_updates_trust_with_double_weight_for_traded_signals():
    st = LStore()
    prices = {"ACME": 104.0, "BAD": 95.0, "SPY": 400.0}
    n = run_shadow_scoring(st, horizon=1, price_fn=lambda sym, sig: prices[sym])
    assert n == 2
    assert st.updates == [(1, "right", 1), (2, "wrong", 2)]
    assert st.src[1] == [7.0, 6.0]   # +1 alpha (right), +2 beta (traded wrong)
    assert st.outcomes[(1, 1)] == pytest.approx(4.0)
