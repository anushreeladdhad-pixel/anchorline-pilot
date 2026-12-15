from app.jobs import build_job_specs
from app.scheduler import JobRecorder, build_scheduler, run_job

EXPECTED = {
    "heartbeat", "news_ingest", "inbox_poll", "premarket_cap_check", "premarket_scan", "daily_report",
    "open_reconcile", "entry_window", "risk_monitor", "time_stop_exits", "post_close",
}


class Recorder(JobRecorder):
    def __init__(self):
        super().__init__(None)
        self.events = []

    def start(self, job):
        self.events.append(("start", job))
        return len(self.events)

    def finish(self, run_id, status, error=None):
        self.events.append(("finish", status, error))


def test_every_prd_job_is_registered():
    sched = build_scheduler(Recorder(), lambda: True)
    assert {j.id for j in sched.get_jobs()} == EXPECTED


def test_cron_jobs_use_new_york_time():
    sched = build_scheduler(Recorder(), lambda: True)
    job = sched.get_job("daily_report")
    assert str(job.trigger.timezone) == "America/New_York"


def test_job_success_is_logged():
    rec = Recorder()
    spec = build_job_specs()[0]
    assert run_job(spec, rec, lambda: True) == "ok"
    assert rec.events[-1][:2] == ("finish", "ok")


def test_job_failure_is_logged_and_contained():
    rec = Recorder()
    spec = build_job_specs()[3].__class__("boom", "x", func=lambda: 1 / 0)
    assert run_job(spec, rec, lambda: True) == "error"
    assert rec.events[-1][1] == "error" and "division" in rec.events[-1][2]


def test_trading_day_jobs_skip_on_closed_days():
    rec = Recorder()
    spec = [s for s in build_job_specs() if s.name == "daily_report"][0]
    assert run_job(spec, rec, lambda: False) == "skipped"
    assert rec.events == []


def test_calendar_failure_does_not_skip_safety_jobs():
    def broken():
        raise RuntimeError("calendar down")
    spec = [s for s in build_job_specs() if s.name == "risk_monitor"][0]
    assert run_job(spec, Recorder(), broken) == "ok"
