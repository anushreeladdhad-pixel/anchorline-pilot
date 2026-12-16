"""Worker entrypoint: python -m app.main  (run from the worker/ directory)."""
from __future__ import annotations

import logging
import sys
import time

from dotenv import load_dotenv

from app.config import load_settings
from app.scheduler import JobRecorder, build_scheduler, start_heartbeat_server
from execution.alpaca_client import Broker, NotPaperAccountError

log = logging.getLogger("worker")


def main() -> int:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    s = load_settings()

    broker = Broker(s.alpaca_key, s.alpaca_secret)
    try:
        account = broker.assert_paper()
    except NotPaperAccountError as exc:
        log.critical("REFUSING TO START: %s", exc)
        return 2
    cfg = broker.configure_account()
    log.info("paper account %s confirmed; max_margin_multiplier=%s no_shorting=%s",
             account.account_number, cfg.max_margin_multiplier, cfg.no_shorting)

    clock = broker.clock()
    log.info("market clock: is_open=%s now=%s next_open=%s next_close=%s",
             clock.is_open, clock.timestamp, clock.next_open, clock.next_close)

    engine = None
    if s.database_url:
        from sqlalchemy import create_engine
        engine = create_engine(s.database_url, pool_pre_ping=True)
    else:
        log.warning("DATABASE_URL not set: job_runs will not be recorded")

    def is_trading_day() -> bool:
        et_today = clock_et_date(broker)
        return len(broker.market_days(et_today, et_today)) > 0

    funcs, on_error = build_trading_funcs(s, broker, engine)
    sched = build_scheduler(JobRecorder(engine), is_trading_day, funcs, on_error)
    sched.start()
    start_heartbeat_server(s.port, sched)
    _keep_awake(sched)
    log.info("scheduler started with %d jobs; heartbeat on :%d", len(sched.get_jobs()), s.port)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        sched.shutdown()
    return 0


def build_trading_funcs(s, broker, engine):
    """Wire Milestone 2 job bodies. Without a database nothing can be audited, so trading jobs stay stubs."""
    import time as _t
    from app.mailer import send_email
    from app.pipeline import Pipeline
    from app.store import Store
    from execution.executor import Executor
    from ingest.fetch import fetch_alpaca_news, fetch_edgar, fetch_wires
    from signals.scoring import AnthropicLLM, GeminiLLM, Scorer
    from datetime import datetime, timedelta, timezone

    last_alert = {}

    def alert(msg: str) -> None:
        log.error("ALERT %s", msg)
        if not (s.alert_email and s.mail_address) or _t.time() - last_alert.get(msg, 0) < 3600:
            return
        last_alert[msg] = _t.time()
        try:
            send_email(s, s.alert_email, "Anchorline ALERT", msg)
        except Exception:
            log.exception("could not send alert email")

    if engine is None:
        log.warning("no DATABASE_URL: trading jobs disabled (stubs only)")
        return {}, lambda name, err: alert("job %s failed: %s" % (name, err))
    store = Store(engine)
    scorer = None
    llm = AnthropicLLM(s.anthropic_api_key) if s.anthropic_api_key else (GeminiLLM(s.gemini_api_key) if s.gemini_api_key else None)
    if llm:
        scorer = Scorer(llm, cost_cb=store.cost,
                        spent_today=lambda: store.spent_since(datetime.now(timezone.utc).replace(hour=0, minute=0, second=0)),
                        budget=s.daily_llm_budget_usd)
    else:
        log.warning("no ANTHROPIC_API_KEY or GEMINI_API_KEY: no scoring, so no new entries (exits still run)")
    fetchers = [lambda: fetch_alpaca_news(s.alpaca_key, s.alpaca_secret, datetime.now(timezone.utc) - timedelta(hours=18)),
                lambda: fetch_edgar(s.sec_user_agent), fetch_wires]
    ex = Executor(broker, store)
    pipe = Pipeline(broker, store, ex, scorer=scorer, fetchers=fetchers, alert=alert)
    from app.m3_jobs import M3Jobs
    import os
    m3 = M3Jobs(s, broker, store, llm, dashboard_url=os.environ.get("DASHBOARD_URL", ""), pipe=pipe)
    funcs = {
        "inbox_poll": m3.inbox_poll if (llm and s.mail_address and s.mail_app_password) else None,
        "daily_report": m3.daily_report,
        "post_close": m3.post_close,
        "news_ingest": (lambda: pipe.ingest_and_score()) if scorer else None,
        "premarket_scan": (lambda: pipe.ingest_and_score()) if scorer else None,
        "premarket_cap_check": pipe.premarket_cap_check,
        "open_reconcile": pipe.reconcile,
        "entry_window": pipe.entry_window,
        "risk_monitor": pipe.risk_monitor,
        "time_stop_exits": pipe.time_stop_exits,
    }
    return {k: v for k, v in funcs.items() if v}, lambda name, err: alert("job %s failed: %s" % (name, err))


def clock_et_date(broker: Broker):
    return broker.clock().timestamp.date()  # Alpaca returns the clock in Eastern time


if __name__ == "__main__":
    sys.exit(main())


def _keep_awake(sched) -> None:
    """On Render's free plan the service sleeps after 15 min without inbound web traffic.
    Pinging our own public URL every 10 min keeps it awake. No-op when not on Render."""
    import os
    url = os.environ.get("RENDER_EXTERNAL_URL")
    if not url:
        return
    import httpx

    def ping() -> None:
        try:
            httpx.get(url.rstrip("/") + "/health", timeout=20)
        except Exception as exc:  # never let a failed ping affect trading jobs
            logging.getLogger("worker").warning("keep-awake ping failed: %s", exc)

    sched.add_job(ping, "interval", minutes=10, id="keep_awake", max_instances=1, coalesce=True)
