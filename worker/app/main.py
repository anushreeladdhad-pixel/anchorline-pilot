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

    sched = build_scheduler(JobRecorder(engine), is_trading_day)
    sched.start()
    start_heartbeat_server(s.port, sched)
    log.info("scheduler started with %d jobs; heartbeat on :%d", len(sched.get_jobs()), s.port)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        sched.shutdown()
    return 0


def clock_et_date(broker: Broker):
    return broker.clock().timestamp.date()  # Alpaca returns the clock in Eastern time


if __name__ == "__main__":
    sys.exit(main())
