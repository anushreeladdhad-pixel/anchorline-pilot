"""F7: shadow scoring and per-source Beta trust."""
from __future__ import annotations

from typing import Callable, Tuple

WRONG_BAND = 1.0   # percentage points of excess return against the prediction


def excess_return(price_now: float, price_base: float, spy_ret_pct: float) -> float:
    return (price_now / price_base - 1.0) * 100.0 - spy_ret_pct


def classify_outcome(stock_ret: float, spy_ret: float, direction: str = "positive") -> str:
    excess = stock_ret - spy_ret
    signed = excess if direction == "positive" else -excess
    return "wrong" if signed < -WRONG_BAND else "right"


def beta_update(alpha: float, beta: float, outcome: str, weight: int = 1) -> Tuple[float, float]:
    return (alpha + weight, beta) if outcome == "right" else (alpha, beta + weight)


def run_shadow_scoring(store, horizon: int, price_fn: Callable[[str, dict], float]) -> int:
    """Mark every scored signal (traded or not) against the stock's move minus SPY over `horizon` trading days.
    Trust is updated once per signal on the 1-day horizon; outcomes of actual trades count double.
    price_fn(symbol, signal_row) returns the price `horizon` trading days after the signal's base date."""
    done = 0
    for s in store.signals_needing_outcome(horizon):
        stock_ret = (price_fn(s["ticker"], s) / s["base"] - 1.0) * 100.0
        spy_ret = (price_fn("SPY", s) / s["spy_base"] - 1.0) * 100.0
        store.set_outcome(s["signal_id"], horizon, stock_ret)
        if horizon == 1:
            outcome = classify_outcome(stock_ret, spy_ret, s["direction"])
            a0, b0 = store.source_params(s["source_id"])
            w = 2 if s["traded"] else 1
            a1, b1 = beta_update(a0, b0, outcome, w)
            store.apply_trust(s["source_id"], s["signal_id"], outcome, a0, a1, b0, b1, w)
        done += 1
    return done
