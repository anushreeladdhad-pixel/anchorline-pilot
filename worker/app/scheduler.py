"""APScheduler wiring. Every run is recorded in job_runs; failures are caught, never crash the worker."""
from __future__ import annotations

import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Callable, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.jobs import JobSpec, build_job_specs

log = logging.getLogger(__name__)
ET = "America/New_York"


class JobRecorder:
    """Writes job_runs rows. Pass a no-op recorder in tests / when no DB is configured."""

    def __init__(self, engine=None):
        self.engine = engine

    def start(self, job: str) -> Optional[int]:
        if self.engine is None:
            return None
        from sqlalchemy import text
        with self.engine.begin() as c:
            return c.execute(text("insert into job_runs (job) values (:j) returning id"), {"j": job}).scalar()

    def finish(self, run_id: Optional[int], status: str, error: Optional[str] = None) -> None:
        if self.engine is None or run_id is None:
            return
        from sqlalchemy import text
        with self.engine.begin() as c:
            c.execute(
                text("update job_runs set finished_at = now(), status = :s, error = :e where id = :i"),
                {"s": status, "e": error, "i": run_id},
            )


def run_job(spec: JobSpec, recorder: JobRecorder, is_trading_day: Callable[[], bool],
            on_error: Optional[Callable[[str, str], None]] = None) -> str:
    """Run one job with logging. Returns 'ok', 'skipped' or 'error'."""
    if spec.trading_days_only:
        try:
            if not is_trading_day():
                return "skipped"
        except Exception:  # calendar lookup failed: run anyway, pure-code safety jobs must not be skipped
            log.exception("trading-day check failed for %s; running anyway", spec.name)
    run_id = recorder.start(spec.name)
    try:
        (spec.func or (lambda: None))()
        recorder.finish(run_id, "ok")
        return "ok"
    except Exception as exc:  # noqa: BLE001
        log.exception("job %s failed", spec.name)
        recorder.finish(run_id, "error", str(exc)[:2000])
        if on_error:
            try:
                on_error(spec.name, str(exc))
            except Exception:  # noqa: BLE001
                log.exception("alert failed for %s", spec.name)
        return "error"


def build_scheduler(recorder: JobRecorder, is_trading_day: Callable[[], bool], funcs: Optional[dict] = None,
                    on_error: Optional[Callable[[str, str], None]] = None) -> BackgroundScheduler:
    sched = BackgroundScheduler(timezone="UTC")
    for spec in build_job_specs(funcs):
        if spec.interval_seconds:
            trigger = IntervalTrigger(seconds=spec.interval_seconds)
        else:
            trigger = CronTrigger(day_of_week="mon-fri", timezone=ET, **spec.cron)
        sched.add_job(
            run_job, trigger, args=[spec, recorder, is_trading_day, on_error],
            id=spec.name, name=spec.name, max_instances=1, coalesce=True, misfire_grace_time=300,
        )
    return sched


class _Heartbeat(BaseHTTPRequestHandler):
    started = time.time()
    last_beat = {"scheduler_running": False}

    def do_GET(self):  # noqa: N802
        if self.path not in ("/", "/health", "/heartbeat"):
            self.send_response(404); self.end_headers(); return
        ok = self.last_beat["scheduler_running"]
        body = ('{"status":"%s","uptime_s":%d}' % ("ok" if ok else "starting", time.time() - self.started)).encode()
        self.send_response(200 if ok else 503)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # silence access logs
        pass


def start_heartbeat_server(port: int, scheduler: BackgroundScheduler) -> HTTPServer:
    class H(_Heartbeat):
        pass
    server = HTTPServer(("0.0.0.0", port), H)
    H.last_beat = {"scheduler_running": False}

    def refresh():
        while True:
            H.last_beat["scheduler_running"] = bool(scheduler.running)
            time.sleep(5)

    threading.Thread(target=refresh, daemon=True).start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
