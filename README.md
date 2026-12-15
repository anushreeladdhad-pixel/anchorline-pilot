# Anchorline Capital news-driven trading pilot

Autonomous paper-trading agent (Alpaca paper only). Full spec: [PRD.md](PRD.md). Decisions: [DECISIONS.md](DECISIONS.md).

**Paper only.** The Alpaca base URL is a constant in `worker/app/config.py`. Startup exits if the account is not a paper account.

## Layout
- `worker/` Python worker (scheduler, ingest, signals, risk gate, execution, learning, inbox, report)
- `db/migrations/` SQL migrations, applied in filename order
- `dashboard/` Next.js dashboard (Milestone 4)

## Setup (Milestone 1)
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r worker/requirements.txt
cp .env.example .env   # fill in paper keys, DATABASE_URL, mail settings
cd worker
python -m pytest                 # unit tests, no network needed
python -m app.migrate            # apply migrations to DATABASE_URL
python -m app.main               # start worker: paper check, clock, scheduler, heartbeat on :8080
```
Secrets live only in environment variables; `.env` is git-ignored.

## Status
Milestone 1 (foundations) in progress. The risk gate (R1-R10) and its tests come first in Milestone 2.
