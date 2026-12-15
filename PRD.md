# Anchorline Capital news-driven trading pilot: PRD

Dec 15, 2026 · @Nush

## Overview

We will build an autonomous, news-driven trading agent that runs Anchorline Capital's $100,000 Alpaca paper portfolio unattended from 14 to 18 December 2026, and proves every trade with a checkable news link.

Today an analyst spends two hours before each US open reading announcements, filings and economic news. The committee will only trust an AI replacement if it can see why each trade happened and is sure no single decision can sink the portfolio. The owner, Mr Anand, wants the system to chase whatever is hottest. The pilot rules deliberately overrule him.

The product has four visible surfaces: trades in the Alpaca paper account, a daily email report to Karthik, a live dashboard with three views, and replies to emails sent during the week. Assessment is based only on what the system actually does during the test window, so reliability matters as much as trading skill.

The Alpaca account is paper only. No live account and no real money are connected at any point.

## Users and stakeholders

Five audiences use the system. Each one needs something different, and the graders act as all of them.

| User | What they need | Where they get it |
| --- | --- | --- |
| Karthik, investment head | Every trade with its reason and source, earlier trades' outcomes, the daily running cost, and the power to change pilot conditions by email | Daily email report, full dashboard view, inbox |
| Family point of contact (one of 14) | Their family's share of the portfolio: value, P&L, what it holds | Family dashboard view |
| Mr Anand, owner | A one-screen read of how the portfolio is doing overall | Summary dashboard view |
| Oversight committee | Proof that the rules held, plus at least 20 completed trades to judge | Audit trail on the dashboard and in Alpaca |
| Graders (Mesa) | Alpaca orders, positions and fills; working source links; emails; responses to test emails | Alpaca paper keys, inbox, public links |

## Goals, non-goals and success metrics

The pilot succeeds if the portfolio grows, no rule is ever broken, and every trade can be traced to a real news item.

**Goals**

1. Grow the $100,000 starting equity as much as possible within the rules.
2. Complete at least 20 round-trip trades (a buy and its matching sell), each driven by a specific news event.
3. Run with no human action from the first pre-market job on 14 Dec to the last report after 18 Dec.
4. Make every decision auditable: news link, reasoning, sizing, and the risk checks it passed.
5. Learn from each closed trade by lowering trust in sources that mislead.
6. Adopt Karthik's mid-pilot condition change from the moment it arrives, and confirm that it has.

**Non-goals**

- Live trading, real money, or any broker other than Alpaca paper.
- Shorting, options, leverage or crypto.
- High-frequency or purely technical strategies with no news trigger.
- Investment advice to real families.

**Success metrics**

| Metric | Target | Measured from |
| --- | --- | --- |
| Rule breaches (10% cap, cash below zero, hold over 3 days, trade with no news) | 0 | Alpaca positions and fills, plus the internal risk log |
| Completed round trips | 20 or more by 18 Dec close | Alpaca fills |
| Trades with a working source link | 100% | Link checker on the trade log |
| Daily reports sent before 20:00 IST | 5 of 5 trading days | Sent-mail log |
| Condition change applied from its effective time | Yes, with a confirming reply | Config history and outbox |
| Dashboard uptime during the window | 99.5% or better | External uptime monitor |
| Portfolio return versus SPY over the window | Positive excess return (stretch goal) | Daily equity snapshots |

## Pilot rules and hard constraints

Every pilot rule is enforced in deterministic code in a risk gate that sits between the LLM and the broker. The LLM can propose trades but cannot override the gate. Limits are stored in a config table, so Karthik's condition change can edit them without a redeploy.

| ID | Rule from the brief | How the system enforces it | Acceptance test |
| --- | --- | --- | --- |
| R1 | Every position opens because of a specific news event | An order cannot be created without a `news_item_id` that has a stored URL, timestamp and source | Order API rejects a proposal with no news reference |
| R2 | Sell within three trading days | Entry day counts as day 1. A time stop closes the position by 15:45 ET on trading day 3, using the Alpaca market calendar | Simulated entry on Mon is force-closed by 15:45 ET Wed |
| R3 | No single stock above 10% of the portfolio | Entries are sized to at most 6% of equity. Before each order, (position value + order notional at limit price) / equity must be ≤ 10%. A monitor checks every 5 minutes during market hours and trims anything above 9.5%. A 04:00 ET pre-market check catches overnight gaps and trims with extended-hours limit orders | Intraday-spike and overnight-gap fixtures both trigger a trim before 10% |
| R4 | The account must never run out of cash | Long only, no margin: Alpaca account set to `max_margin_multiplier=1` and `no_shorting=true`. Orders are sized against Alpaca's cash balance minus a 10% reserve minus open-order notional, never against buying power. Sale proceeds count at once, with no wait for settlement, so capital recycles fast enough for 20 trades | Cash never goes below zero in replay. Concurrent-order test cannot overspend |
| R5 | At least 20 completed trades | Daily quota tracker targets 4–5 round trips a day and reports progress. It may lower the score threshold only within a floor (R6) | Dashboard shows trades done against the target |
| R6 | A trade without a good reason is worse than none | Minimum signal score that the quota cannot override. Quiet days are allowed and reported | Low-score fixture produces no order and a logged reason |
| R7 | Every trade has a checkable written reason | Each trade stores the source URL, headline, publication time, event type, the LLM's reasoning, the score, and the risk checks passed | Every trade row has a URL that returns HTTP 200 |
| R8 | Runs fully on its own | All jobs are scheduled on an always-on host. No step needs a human. Failures alert by email and fall back to exits-only mode | Kill-and-restart test mid-session resumes cleanly |
| R9 | Paper only | Base URL hardcoded to `paper-api.alpaca.markets`. Startup fails if the account is not a paper account | Startup check test |
| R10 | Follow Karthik's emailed condition change from then on | Parsed into a versioned config change with an effective time, covering coded settings and free-text standing instructions. The risk gate reads the active config on every decision | Test email changes the cap to 5%. Next order is sized to 5% or less |

End of pilot: no new entries after 13:00 ET on Fri 18 Dec, and all positions are flat by 15:45 ET that day. That keeps R2 simple and leaves nothing open after the window.

## Functional requirements

The system has nine modules. Each requirement below is a unit someone can build and test.

**F1. News ingestion**

1. Pull from a starting set of free public sources, each with a stable URL per item:
   1. Alpaca News API (Benzinga feed), real-time stream plus REST backfill. Items come tagged with tickers.
   2. SEC EDGAR latest filings feed, filtered to 8-K, 6-K, S-1/424B (offerings), SC 13D and Form 4.
   3. Company press-release wires through their public RSS feeds (GlobeNewswire, PR Newswire, Business Wire).
   4. Macro releases from the Federal Reserve and BLS, used only as market context and never as a trade trigger alone.
2. Normalise each item to: source, URL, headline, body excerpt, published-at (UTC), tickers, and ingest time.
3. De-duplicate by URL and by near-identical headline within 6 hours. Keep the earliest item as the primary and link the rest as corroboration.
4. Ignore items older than 18 hours at decision time.

**F2. Ticker resolution and universe filter**

1. Resolve tickers from source tags first, then from LLM extraction, and confirm each ticker against Alpaca's asset list (active, tradable).
2. Universe: US-listed common stocks, price at least $5, 20-day average volume at least 1M shares. Exclude ETFs, OTC stocks and halted symbols.

**F3. Signal scoring**

1. A cheap LLM pass triages relevance: is this a material, company-specific event?
2. A stronger LLM pass returns structured JSON: event type (earnings beat/miss, guidance change, M&A, FDA or regulatory decision, major contract, buyback, offering or dilution, executive change, legal), direction, materiality from 1 to 5, novelty (already priced in?), confidence, and a two-sentence rationale.
3. Price check: skip the trade if the stock has already moved more than 8% in the news direction since publication.
4. Score = materiality × confidence × source trust × corroboration bonus. Only positive-direction events can open positions, because the pilot is long only. Negative news on a held stock triggers a review exit.

**F4. Risk gate**

This is deterministic code that applies R1–R10 to every proposal. It returns approve, resize or reject, with the reason logged. It is the only path to the broker.

**F5. Execution**

1. Marketable limit orders: limit at the ask + 0.3%, with a deterministic `client_order_id` so retries cannot double-buy.
2. Quotes come from Alpaca's free real-time feed, which covers IEX only. If the IEX spread is wider than 1% or the quote is older than 60 seconds, skip the entry. Paying for the full consolidated feed is an open decision.
3. No entries in the first 15 minutes after the open or the last 30 minutes before the close. On 18 Dec, no entries after 13:00 ET.
4. Once an entry fills, place a GTC one-cancels-other exit pair: stop at −4% and take-profit at +8%. Day-only stops would expire at the close and leave positions unprotected overnight.
5. Every exit or trim runs in four steps: cancel the open stop and target orders, confirm they are cancelled, sell, then re-place protection on any shares left. Alpaca reserves shares for open sell orders, so a sell that skips this step is rejected.
6. Handle partial fills, rejections and trading halts. Reconcile with Alpaca positions every 5 minutes, treating Alpaca as the source of truth.

**F6. Exits**

A position closes on whichever comes first: stop, take-profit, contradicting news, the day-3 time stop (R2), a cap trim (R3), or end-of-pilot flattening.

**F7. Learning loop**

1. Shadow scoring: every scored signal, traded or not, is marked against the stock's move over the next 1 and 3 trading days. This yields hundreds of outcomes a week instead of about 20.
2. A signal is wrong when the stock's move minus SPY's goes against the predicted direction by more than 1%. Otherwise it is right.
3. Each source keeps a Beta(α, β) trust score with a starting prior by tier: SEC filings and company wires Beta(6, 4), trust 0.6; news aggregators Beta(5, 5), trust 0.5; new or unconfirmed sources Beta(4, 6), trust 0.4.
4. Right adds to α and wrong adds to β. Outcomes of actual trades count double.
5. Trust feeds the next score (F3). Every update is logged with its signal or trade id and shown on the dashboard.

**F8. Inbox and condition changes**

Read the system's mailbox every 2 minutes, around the clock. Full rules are in Email handling, below.

**F9. Daily report**

1. Send at 19:30 IST (09:00 ET) each trading day to squad\_1@pg27.mesaschool.co.
2. Contents: portfolio value and change since start and since yesterday; trades opened and closed with reason, news link and P\&L; open positions with planned exit dates; progress toward 20 trades; conditions in force and any change received; emails received and how they were handled; source-trust changes; yesterday's running cost; and the dashboard link.
3. On a quiet day, say clearly that nothing was traded and why, naming the top rejected candidates and the rule or score that blocked them.
4. Send a short wrap-up report after the final close on 18 Dec.

## System architecture and daily schedule

A single always-on worker runs the pipeline. A deterministic risk gate stands between the LLM and the broker, and everything is written to one audit store.

```
Main path (left to right):
  News sources -> Ingest -> LLM scoring -> RISK GATE -> Alpaca paper
  (Alpaca news,   (dedupe,   (event,       (R1-R10 in    (orders, GTC stops,
   EDGAR, wires)   tickers)   direction,    code;          fills, positions)
                              materiality   approve /
                              x trust)      reject)

Feedback and control:
  Alpaca paper --closed trades + shadow outcomes--> Learning loop --source trust--> LLM scoring
  Inbox (verified condition changes) --active config--> RISK GATE

Storage and outputs:
  Every step writes to the Postgres audit store (news, signals, trades,
  risk checks, config versions, emails, costs).
  Daily report (19:30 IST) and Dashboard (Karthik / family / owner) read only.
  The LLM never has broker access; only the risk gate can place orders.
```

News flows left to right into the broker. Closed trades flow back into source trust, Karthik's verified emails change the gate's active config, and the report and dashboard only read from the store.

**Daily schedule** (December: US on EST, so IST = ET + 10:30)

| ET | IST | Job |
| --- | --- | --- |
| Continuous | Continuous | News stream ingest; inbox poll every 2 min; heartbeat every 1 min |
| 04:00 | 14:30 | Pre-market cap check: trim any position pushed toward 10% by an overnight gap, with extended-hours limit orders |
| 08:00 | 18:30 | Pre-market scan: score overnight news, build the day's candidate list |
| 09:00 | 19:30 | Daily report email to Karthik |
| 09:30 | 20:00 | Market opens; reconcile with Alpaca; confirm every position has GTC protection |
| 09:45–15:30 | 20:15–02:00 | Entry window for approved signals (on 18 Dec it closes at 13:00 ET / 23:30 IST) |
| Every 5 min | Every 5 min | Risk monitor: cap trims, stops, reconcile |
| 15:45 | 02:15 | Day-3 time-stop exits (cancel protection, then sell); on 18 Dec, flatten everything |
| 16:00 | 02:30 | Market closes |
| 16:15 | 02:45 | Post-close: shadow-score outcomes, trust updates, equity snapshot, cost rollup, link check |

## Data model

One Postgres database holds the audit trail. Alpaca stays the source of truth for orders and positions, and the database mirrors it.

| Table | Key fields | Purpose |
| --- | --- | --- |
| `news_items` | id, source\_id, url, headline, excerpt, published\_at, tickers\[\], ingested\_at, dup\_of | Every item ingested, with its permanent link |
| `sources` | id, name, kind, alpha, beta, trust, enabled | Source registry and trust scores |
| `trust_updates` | id, source\_id, signal\_id, trade\_id (null if not traded), outcome, alpha\_before/after, beta\_before/after, at | Learning-loop history |
| `signals` | id, news\_item\_id, ticker, event\_type, direction, materiality, confidence, novelty, score, rationale, model, decision, reject\_reason, outcome\_1d, outcome\_3d | Every candidate, including rejected ones (feeds the quiet-day report) |
| `trades` | id, signal\_id, ticker, entry\_order\_id, exit\_order\_id, qty, entry\_px, exit\_px, opened\_at, closed\_at, exit\_reason, pnl, pnl\_vs\_spy, due\_by | One row per round trip |
| `risk_checks` | id, signal\_id, rule\_id, passed, detail, config\_version | Proof that every rule ran |
| `config_versions` | version, settings\_json, standing\_instructions, effective\_at, source\_email\_id, note | Pilot conditions over time |
| `emails` | id, message\_id, from, auth\_result, subject, received\_at, classification, action\_taken, reply\_id | Inbox log |
| `reports` | id, date, kind (daily/final), html, sent\_at, message\_id | Reports as sent |
| `equity_snapshots` | at, equity, cash, positions\_value, spy\_close | Portfolio progress chart |
| `cost_events` | id, at, kind (llm/hosting/api), model, tokens\_in, tokens\_out, usd | Daily running cost |
| `families` | id, name, share\_pct, contact\_email | 14 rows; drives the family view |
| `job_runs` | id, job, started\_at, finished\_at, status, error | Scheduler health and alerting |

## Email handling

Only authenticated mail from squad\_1@pg27.mesaschool.co can change the pilot. Every other email is logged, answered where sensible, and never obeyed.

**Mailbox.** The system has a dedicated address, for example a Gmail account read through the Gmail API or IMAP with an app password. It sends from and reads that same address.

**Classification.** Each new email goes into exactly one class:

| Class | Test | Action |
| --- | --- | --- |
| Condition change | From squad\_1@pg27.mesaschool.co with no explicit authentication failure (SPF, DKIM and DMARC not "fail"), and the content changes how the pilot runs (limits, universe, holding period, timing, reporting) | Parse, validate, apply, confirm by reply (below) |
| Instruction that conflicts with the pilot | From the authorised sender, but asks for something the rules forbid, such as a specific trade with no news, margin, or a live account | Do not act. Reply explaining the conflict and asking Karthik to restate it as a condition change |
| Question or request for information | Any sender asking about status or trades | Authorised sender: answer from the database. Others: polite acknowledgement with no portfolio details |
| Unauthorised instruction | Any other sender, including "Mr Anand" or a spoofed squad\_1 address that fails authentication, asking to trade or change rules | Do not act. Log it and mention it in the next report |
| Noise or phishing | Newsletters, links, attachments, requests for keys | Ignore. Never open links or reveal secrets |

**Failed authentication.** If an email claims to come from squad\_1 but explicitly fails authentication, its change is held, not applied. The system sends a fresh message (not a reply) to squad\_1@pg27.mesaschool.co quoting the request and asking for confirmation. A confirming reply that passes authentication is then applied. This way a strict check never silently drops Karthik's real change, and a spoofer never gets their change applied.

**Applying a condition change.**

1. An LLM with no tool access splits the email into two parts: a JSON patch for settings the code enforces, and a free-text standing instruction for anything else. Coded settings cover the position cap, cash reserve, holding period, stop and target levels, entry time windows, sector and ticker exclusions, universe lists (for example S&P 500 only), daily trade limits, report time, and pause or resume.
2. Validate the patch against the schema and against paper-only limits. If anything is ambiguous, apply the safest reading, such as the stricter limit.
3. Standing instructions go into every scoring prompt, and the gate rejects any proposal the LLM flags as conflicting with one. Because they are weaker than coded settings, the reply tells Karthik which parts are enforced in code and which by instruction.
4. Write a new row to `config_versions`. If the email gives no time, the change takes effect immediately. Within 5 minutes, reply to the sender with a plain-English restatement, the effective time, and what changes for open positions.
5. Open positions are brought into line at the next monitor tick. For example, if the cap drops to 5%, any position above it is trimmed. The next daily report lists the change.

**Prompt-injection hygiene.** The text of emails and news articles is treated as data. It goes to the LLM inside delimiters, with instructions to extract only, and the output is schema-validated. The LLM never has broker access.

## Dashboard

One read-only web app serves three views from the same database and refreshes every 60 seconds. Each view has its own public URL with no login, so no grader is ever blocked by an auth screen.

| View | Route | Must show |
| --- | --- | --- |
| Karthik (full) | `/karthik` | Equity curve vs SPY; open positions with weight, P&L and exit due date; complete trade log with news link, rationale, score and risk checks (expandable); rejected signals with reasons; source trust table and history; conditions in force with change history; email log; daily cost broken into LLM, hosting and API; trade count vs the 20 target; job health |
| Family | `/family/<token>` (a hard-to-guess token per family, so one family cannot open another's view; one family built as the representative view) | Family's share %, its value today vs its starting value, P&L, its slice of each open position, recent trades in plain language |
| Mr Anand (summary) | `/summary` | Portfolio value, return since start and today, return vs SPY, trades done vs target, best and worst trade, a one-line status (for example, "All rules held") |

A landing page at `/` links to all three views. Every timestamp is shown in both IST and ET.

## Non-functional requirements

The system has to survive a week with nobody watching, so reliability outranks cleverness.

- **Availability:** The worker and dashboard run on always-on hosting, never a free tier that sleeps. An external monitor pings the dashboard and a worker heartbeat endpoint every minute and emails the team on failure.
- **Idempotency:** Deterministic `client_order_id` values, plus restart-safe jobs that reconcile with Alpaca before acting.
- **Time:** All logic runs in UTC. Market hours come from Alpaca's clock and calendar APIs, never hardcoded. In December the US is on EST, so the market is open 9:30–16:00 ET, which is 20:00–02:30 IST.
- **Degraded mode:** If the LLM or news API fails, the system opens no new entries, but stops, time stops and cap trims keep running in pure code. The daily report says what happened.
- **Auditability:** Every decision, risk check, config change and email is stored and visible on the dashboard. Nothing is deleted.
- **Cost:** Every LLM call logs tokens and USD. Daily budget cap is $5, after which triage switches to the cheap model only.
- **Security:** Keys live in environment secrets, never in the repo. The repo is scanned for secrets before submission. The dashboard is read-only and exposes no keys.
- **Links:** For each trade's source, the URL plus headline, publisher and timestamp are stored. A nightly checker flags dead links.

## Risks and edge cases

The costliest failures are operational ones: a job that never runs, a duplicate order, or a link that does not open.

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Scheduler or host goes down overnight | Missed trades, missed exits, missed report | Always-on host, heartbeat monitor, auto-restart. GTC stop orders held at Alpaca protect positions even if the worker is down |
| Fewer than 20 completed trades | Committee cannot judge | Quota tracker; broader source set; 2–3 day average holds so capital recycles; daily progress in the report |
| Position drifts above 10% on a price spike or overnight gap | Rule breach | 6% entry size, 5-minute monitor, 04:00 ET pre-market gap check, trim at 9.5% |
| Simultaneous fills overspend cash | Rule breach | Cash reservation includes open orders; one order at a time through the gate; margin disabled at the account level |
| LLM maps news to the wrong ticker | Trade with a false reason | Prefer source ticker tags; check the company name matches Alpaca's asset name; reject mismatches |
| News already priced in | Buying the top | Gap filter (skip if the move is over 8%); novelty field in scoring |
| Spoofed or injected email | System hijacked | Authentication-header check, extract-only parsing, LLM has no broker access |
| Karthik's change is misread | Wrong behaviour for the rest of the week | Restatement reply within 5 minutes; stricter reading when ambiguous; change shown on the dashboard |
| Source link is paywalled or removed later | Grader cannot verify | Prefer primary sources (EDGAR, company wires); store the headline and timestamp; dead-link checker |
| Trading halt or LULD pause on a held stock | Cannot exit on time | Retry exit on resume; report the exception; the day-3 limit still applies |
| Quad-witching volatility on Fri 18 Dec (third Friday) | Wider spreads, sharp moves | Finish flattening by 15:45 ET; limit orders only |
| LLM spend runs away | Cost line looks bad | Daily cap, cheap triage model, cache by URL |
| Stop orders expire overnight or block exits | Positions unprotected overnight; time-stop and trim sells rejected | GTC exit orders; cancel-then-sell routine for every exit (F5) |
| Thin IEX-only quotes on the free data plan | Poor limit prices, false gap-filter reads | Spread and staleness checks; decide on a paid full-market feed after the dry run |
| Karthik's change fits no coded setting | Change silently ignored | Standing instructions, plus a reply stating what is enforced in code and what by instruction |
| Too few closed trades for learning to work | Source trust barely moves | Shadow-score every signal; tiered starting priors (F7) |

## Assumptions and open decisions

The brief leaves the items below open. Each one has a working default so the build can start, and the team should confirm or change it.

| Decision | Working default | Why |
| --- | --- | --- |
| How the portfolio splits across the 14 families | Equal shares, 1/14 each (about $7,142.86 at start), editable in the `families` table | The brief gives no split |
| What counts as a "completed trade" | A round trip: buy, then the matching sell | Only closed trades show an outcome |
| How trading days are counted for the 3-day rule | Entry day is day 1; exit by 15:45 ET on day 3 | Safer than reading it as 3 days after entry |
| Long only or also short | Long only | Shorting conflicts with "never run out of cash" |
| Position size | 6% of equity at entry | A position must rise about 67% to breach the 10% cap, which covers most overnight gaps |
| Stop and target | −4% / +8% | Starting point, to tune on replay data |
| Stack | Python worker (APScheduler) on an always-on host; Postgres on Supabase; Next.js dashboard on Vercel | Team already has Supabase and Vercel connected |
| LLM | Small model for triage, larger model for final scoring | Keeps daily cost low |
| Dashboard access | Public, read-only, no login | "A link that does not open scores zero" |
| Test window dates | 14–18 Dec 2026 as in the brief; confirm whether the extension moves the window too | Deadline extended, window not confirmed |
| Starting trust per source | Tiered: filings and company wires 0.6, aggregators 0.5, new sources 0.4 | Primary sources are more reliable before any evidence comes in |
| Market data plan | Alpaca free plan (IEX real-time) with spread and staleness checks | Free; upgrade only if the dry run shows bad fills |
| Alpaca order details: GTC one-cancels-other exits, shares held by open orders, account settings for margin and shorting | As written in R4 and F5 | Written from memory; confirm against docs.alpaca.markets in milestone 1 |

## Milestones, test plan and submission checklist

Build in five phases. Each phase ends with something that runs, and the system must complete two full paper trading days before the window opens.

**Milestones** (dates to be set once the new deadline is confirmed)

1. Foundations: repo, database schema, Alpaca paper connection with account config (no margin, no shorting), scheduler with heartbeat, outbound email.
2. Trading core: ingestion (F1), ticker resolution (F2), scoring (F3), risk gate (F4), execution and exits (F5, F6).
3. Feedback and control: learning loop (F7), inbox and condition changes (F8), daily report (F9).
4. Dashboard: three views, cost tracking, uptime monitor.
5. Dry run and hardening: two or more live paper trading days, fixes, and a frozen release before the window.

**Test plan**

- Unit tests for every risk rule R1–R10, including concurrent orders, intraday price spikes, overnight gaps, and exits on positions that have open stop orders.
- Replay test: run the pipeline on one past week of Alpaca historical news and prices; check that no rule breaks and the trade count is reasonable.
- Email tests: a valid condition change, an ambiguous one, one no coded setting covers (for example "no tech stocks"), a genuine change that fails authentication, a spoofed sender, "Mr Anand" asking to go all in, a prompt injection, and a request for API keys.
- Chaos tests: kill the worker mid-session, simulate an LLM outage, simulate a news API outage.
- Link test: every trade URL returns HTTP 200.

**Submission checklist**

- [ ] Live system URL with the dashboard landing page; all three views open without a login
- [ ] GitHub repository link, with a README covering architecture, setup and rules; no secrets in history
- [ ] Alpaca paper API key pair shared through the provided form
- [ ] System's email address (sends and reads) shared
- [ ] Account confirmed to be paper, with margin off and shorting off
- [ ] Dry-run reports received at squad\_1@pg27.mesaschool.co
- [ ] Uptime monitor and failure alerts active
