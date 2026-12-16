"""Job registry. Every job from the PRD daily schedule exists as a stub that logs to job_runs.

Real bodies arrive in later milestones; each stub is replaced in place, keeping its name and trigger.
All triggers are defined in America/New_York so DST is handled by the zone, and Alpaca's calendar
decides whether a given day is a trading day (the market_day guard in scheduler.run_job).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional


@dataclass(frozen=True)
class JobSpec:
    name: str
    description: str
    cron: Optional[dict] = None       # APScheduler cron kwargs, evaluated in America/New_York
    interval_seconds: Optional[int] = None
    trading_days_only: bool = True    # skip when Alpaca says the market is closed all day
    func: Optional[Callable[[], None]] = None


def _stub(_name: str) -> Callable[[], None]:
    def run() -> None:
        return None  # milestone stub: success with no work
    return run


def build_job_specs(funcs: Optional[dict] = None) -> List[JobSpec]:
    specs = [
        JobSpec("heartbeat", "Worker liveness record", interval_seconds=60, trading_days_only=False),
        JobSpec("news_ingest", "News stream and backfill ingest (F1)", interval_seconds=60, trading_days_only=False),
        JobSpec("inbox_poll", "Read mailbox every 2 minutes (F8)", interval_seconds=120, trading_days_only=False),
        JobSpec("premarket_cap_check", "04:00 ET gap trim, extended-hours limits (R3)", cron=dict(hour=4, minute=0)),
        JobSpec("premarket_scan", "08:00 ET score overnight news, build candidates", cron=dict(hour=8, minute=0)),
        JobSpec("daily_report", "09:00 ET report to Karthik (F9)", cron=dict(hour=9, minute=0)),
        JobSpec("open_reconcile", "09:30 ET reconcile and confirm GTC protection", cron=dict(hour=9, minute=30)),
        JobSpec("entry_window", "Approved signals to the gate, every 5 min in window (F4/F5)",
                cron=dict(hour="9-15", minute="*/5")),
        JobSpec("risk_monitor", "Every 5 min: cap trims, stops, reconcile (R3)",
                cron=dict(hour="9-15", minute="*/5")),
        JobSpec("time_stop_exits", "15:45 ET day-3 exits; flatten on 18 Dec (R2)", cron=dict(hour=15, minute=45)),
        JobSpec("post_close", "16:15 ET shadow-score, trust, equity snapshot, cost, link check",
                cron=dict(hour=16, minute=15)),
    ]
    funcs = funcs or {}
    import dataclasses
    return [dataclasses.replace(sp, func=funcs.get(sp.name, sp.func)) for sp in specs]
