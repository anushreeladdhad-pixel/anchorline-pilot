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

## Architecture
```
News (Alpaca/Benzinga, EDGAR, wires) -> ingest + dedupe -> ticker check -> LLM scoring (Gemini free tier or Claude)
   -> RISK GATE (risk/gate.py, R1-R10, deterministic) -> executor -> Alpaca paper
Alpaca fills -> learning loop -> source trust -> next score          Inbox (squad_1 only) -> new config version -> gate
Everything is written to Postgres (Supabase). The dashboard and daily report only read from it.
```
The LLM never has broker access: `execution/` only acts on gate decisions, and `signals/` never imports it.

## Rules and where they are enforced
R1 news reference, R3 10% cap (6% entries, 9.5% trim), R4 cash reserve and no margin, R6 score floor, R9 paper only,
R10 emailed config: `risk/gate.py` (35 tests). R2 time stops: `time_stop_positions`, run at 15:45 ET by `app/pipeline.py`.
Exits always cancel protective orders, confirm, sell, then re-protect (`execution/executor.py`).

## Run
Worker: `cd worker && python -m app.main` (needs `.env`; heartbeat at `:8080/health`). Docker: `worker/Dockerfile`.
LLM: set `GEMINI_API_KEY` (free) or `ANTHROPIC_API_KEY`. Mailbox: set `INBOX_DEDICATED=1` only if the mailbox is used by the pilot alone;
otherwise the worker reads only mail from the authorised sender.
Dashboard: `cd dashboard && npm i && DATABASE_URL=... npm run dev` (deployed on Vercel; set `DATABASE_URL` there).

## Tests
`cd worker && python -m pytest` runs 116 unit tests with no network. Paper-order integration tests run only with `RUN_PAPER_ORDER_TESTS=1`.

## Status
Milestones 1-4 built. Milestone 5 (dry run and hardening) in progress. Not yet verified live: order placement (first market open).
