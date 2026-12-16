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

## Milestone 2

13. **Gate never loosens limits.** `GateConfig.from_settings` clamps the cap to 10%, entry size to the cap, trim trigger to 95% of the cap. Emailed config (R10) can tighten, never loosen, the pilot rules.
14. **Score threshold.** `min_score` 0.30, hard `score_floor` 0.25. After 12:00 ET, if opened trades are under half the daily target, the pipeline lowers `min_score` by 0.05 but never below the floor (R5 vs R6).
15. **EDGAR.** Forms 8-K, 6-K, 424B and SC 13D only. Form 4 is dropped for now: ~hundreds per hour, almost all non-events, and each would cost a triage call. Filings map to tickers via SEC's CIK file; unmapped filers are skipped.
16. **Wires.** GlobeNewswire and PR Newswire RSS. Business Wire's feed URL was not verified, so it is left out. Fed and BLS macro items are not ingested: they are context only and never a trigger.
17. **Gap filter.** Price at publication = first IEX 1-minute bar at or after the timestamp, else the prior SIP daily close. If neither exists the gap reads 0, so this filter is weaker on illiquid names (the volume and spread filters still apply).
18. **Exit limits.** Exits are limit orders below the bid (0.5%, then 1%, then 2%, re-priced if unfilled). Limit-only matches the PRD note for 18 Dec quad witching.
19. **Re-protection.** After a trim, the remaining shares get a fresh GTC OCO. In the 04:00 extended-hours trim, OCO cannot be placed, so protection is restored by the 09:30 reconcile and the 5-minute monitor.
20. **ETFs.** Alpaca's asset record has no ETF flag. The universe relies on the volume and price filters plus the headline-name match; an explicit ETF name filter is a follow-up.
21. **SQL.** Store SQL was run against the real Supabase project inside a rolled-back transaction (insert news/signal/risk check/trade/close/cost all valid).
22. **Not yet verified live:** order placement against Alpaca (market closed when written; needs `RUN_PAPER_ORDER_TESTS=1` during market hours), and the scoring prompts against the real Anthropic API (no key yet).

## Milestone 3

23. **Trust updates happen on the 1-day shadow outcome.** One update per signal (weight 1, or 2 if the signal became a trade). The 3-day outcome is stored for the dashboard but does not update trust again, so a signal is never counted twice. Base price is the close on the signal's date; outcome is the close `horizon` trading days later, minus SPY.
24. **Email classification is LLM-extract plus deterministic overlay.** The model only returns an intent and a patch. Who the sender is, whether authentication failed, what may be applied and whether to reply are decided in code (`inbox/handler.py`). Other senders are never replied to except a plain acknowledgement of a question (no portfolio details); unauthorised instructions get no reply, to avoid backscatter to a spoofed address.
25. **Failed authentication.** Only an explicit `fail` for SPF, DKIM or DMARC counts. The change is held in `emails.action_taken` as `held:{json}`, a fresh message (not a reply) goes to squad_1, and an authenticated confirmation applies it.
26. **Patch limits.** `inbox/patch.py` drops unknown keys and clamps values to the pilot rules (cap at most 10%, hold at most 3 days, reserve at least 0). Emailed changes can tighten limits but cannot break R2/R3/R4.
27. **Report time.** The 09:00 ET job sends once per day (checked against `reports`), so a restart cannot send a duplicate. A `report_time_et` change is stored but the job time itself is fixed at 09:00 ET for the pilot.
28. **Final report** is sent by `post_close` on 18 Dec.
29. **Verified:** all new SQL was run against Supabase in a rolled-back transaction. Not verified live: IMAP polling, Anthropic calls, and sending the report (no DB password or Anthropic key yet).

## Milestone 4

30. **Dashboard** is a Next.js app in `dashboard/` that only reads the database (SELECT statements only, server-side, no Alpaca keys, no write path). Production URL: https://anchorline-dashboard-rho.vercel.app (routes `/`, `/karthik`, `/summary`, `/family/<token>`). Pages auto-refresh every 60 seconds and show IST and ET.
31. **Live positions** are mirrored by the worker into `positions_live` and `equity_snapshots` every 5 minutes during market hours (migration 003), so the dashboard never needs broker access.
32. **Summary status line** is computed, not typed: it says "All rules held" only if no live position is above 10%, cash is not negative and no position is past its exit date.
33. **Unverified:** the uptime monitor (needs an account on a monitoring service) and the worker host. The worker currently runs on the developer's Mac.

## 2026-12-16 Entry rejections for timing or quote are retried, not final
Found at the first market open: signals scoring 0.40 (e.g. UNH) were marked rejected because the entry-window job ran at 09:40 ET, before the window opens at 09:45, and a rejection is permanent. The job also held one market-clock reading for its whole loop (about 5 minutes for 70 signals). Now a signal that fails only WINDOW or QUOTE stays pending and is re-checked on the next 5-minute run, and the clock is refreshed every 30 s inside the loop. All other failures (score, direction, universe, gap, caps) remain final.
