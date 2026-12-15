from app.config import load_settings
from app.mailer import send_email
from app.migrate import migration_files


class FakeSMTP:
    sent = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, u, p):
        self.login_args = (u, p)

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


def test_send_email_builds_message():
    s = load_settings({"MAIL_ADDRESS": "bot@example.com", "MAIL_APP_PASSWORD": "pw"})
    mid = send_email(s, "me@example.com", "Test", "hello", smtp_factory=FakeSMTP)
    msg = FakeSMTP.sent[-1]
    assert msg["To"] == "me@example.com" and msg["From"] == "bot@example.com"
    assert msg["Message-ID"] == mid


def test_settings_defaults_and_paper_url_not_configurable():
    s = load_settings({})
    assert s.report_to == "squad_1@pg27.mesaschool.co" and s.daily_llm_budget_usd == 5.0
    assert not hasattr(s, "alpaca_base_url")


def test_migrations_are_ordered_and_cover_prd_tables():
    files = migration_files()
    assert [f.name for f in files] == sorted(f.name for f in files) and files
    sql = files[0].read_text().lower()
    for table in ["news_items", "sources", "trust_updates", "signals", "trades", "risk_checks",
                  "config_versions", "emails", "reports", "equity_snapshots", "cost_events",
                  "families", "job_runs"]:
        assert "create table %s " % table in sql
    assert "generate_series(1, 14)" in sql and "cascade" not in sql
