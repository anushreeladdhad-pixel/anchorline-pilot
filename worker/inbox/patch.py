"""Validate an LLM-extracted config patch. Unknown keys are dropped; values are clamped to pilot limits.
Ambiguity resolves to the stricter reading (clamping only ever tightens relative to the pilot rules)."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

NUM = {  # key: (min, max, cast)
    "position_cap_pct": (0.5, 10.0, float), "entry_size_pct": (0.5, 10.0, float), "trim_at_pct": (0.5, 9.5, float),
    "cash_reserve_pct": (0.0, 100.0, float), "max_hold_trading_days": (1, 3, int), "stop_pct": (-50.0, -0.5, float),
    "take_profit_pct": (0.5, 100.0, float), "min_price": (0.0, 10_000.0, float), "min_avg_volume": (0.0, 1e10, float),
    "max_gap_pct": (0.5, 100.0, float), "entry_start_after_open_min": (0, 390, int),
    "entry_stop_before_close_min": (0, 390, int), "daily_roundtrip_target": (0, 50, int),
    "daily_trade_limit": (0, 100, int), "min_score": (0.0, 1.0, float),
}
LISTS = ("excluded_tickers", "allowed_tickers")


def validate_patch(patch: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    clean: Dict[str, Any] = {}
    notes: List[str] = []
    for k, v in (patch or {}).items():
        if k in NUM:
            lo, hi, cast = NUM[k]
            try:
                x = cast(v)
            except (TypeError, ValueError):
                notes.append("ignored %s: not a number" % k)
                continue
            y = min(max(x, lo), hi)
            if y != x:
                notes.append("%s clamped to %s (pilot limit)" % (k, y))
            clean[k] = y
        elif k == "paused":
            clean[k] = bool(v)
        elif k in LISTS and isinstance(v, list):
            clean[k] = [str(t).upper() for t in v if re.fullmatch(r"[A-Za-z.\-]{1,6}", str(t))]
        elif k == "report_time_et" and re.fullmatch(r"\d{2}:\d{2}", str(v)):
            clean[k] = str(v)
        else:
            notes.append("ignored unknown or invalid setting %s" % k)
    return clean, notes
