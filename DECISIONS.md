# Decisions

Format: date, decision, why, alternatives.

## 2026-12-15 Milestone 1

1. **Repo location**: `~/Downloads/anchorline-pilot`. The earlier working folder held unrelated projects and was not a git repo.
2. **Python version**: production target is 3.12 (Dockerfile). Local machine only has 3.9.6, so the code is kept 3.9-compatible (`Optional[...]`, `from __future__ import annotations`, no `X | Y` in pydantic models). Alternative: install 3.12 via uv/pyenv; skipped to avoid running an installer script.
3. **Email**: IMAP/SMTP with a Gmail app password, not the Gmail API. Google OAuth apps in "testing" mode have refresh tokens that expire after 7 days, which could kill the inbox mid-pilot. IMAP also gives the raw `Authentication-Results` header for SPF/DKIM/DMARC. Needs 2FA on the mailbox.
4. **Host**: recommend Railway (simple env secrets, always-on, HTTP health check). Fly.io is the alternative. Not yet deployed.
5. **Paper check (R9)**: two hard checks at startup: the client's base URL must equal `https://paper-api.alpaca.markets` (the URL is a constant, not an env var), and the account number must start with `PA`. The `PA` prefix is from memory/convention and must be confirmed with the real paper keys; if wrong, startup fails closed.
6. **Account configuration**: `set_account_configurations` in alpaca-py sends the whole config model, so we read the current config, change only `max_margin_multiplier="1"` and `no_shorting=True`, write it back, and fail if it did not take.
7. **No order placement in Milestone 1.** The wrapper is read-only apart from account configuration. Orders arrive in Milestone 2 after the gate and its tests.
8. **Scheduler**: all cron jobs are in `America/New_York` (DST-safe) and run Mon-Fri; each also checks Alpaca's calendar and skips on holidays. If the calendar lookup fails the job runs anyway, so safety jobs are never skipped by an outage. Entry-window timing (09:45-15:30, 13:00 on 18 Dec) is enforced inside the job in Milestone 2, not by the cron expression.
9. **Config v1** is seeded in `config_versions` with PRD defaults; changes are new rows only (nothing is updated or deleted).
10. **Family tokens** are two concatenated UUIDs (64 hex chars) generated in SQL, so they are not guessable.
11. **Universe volume filter (PRD change proposed)**: compute 20-day average volume from delayed SIP daily bars (end at least 15 min old), not IEX bars; IEX volume is a small fraction of consolidated volume and would reject nearly everything.
12. **Stops and extended hours (PRD change proposed)**: stop orders are not extended-hours eligible, so the 04:00 ET trim with limit orders is the only gap protection.
