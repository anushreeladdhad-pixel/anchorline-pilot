-- 001: audit store from PRD "Data model". All timestamps are UTC (timestamptz).
-- Nothing is ever deleted: no cascading deletes anywhere.

create table sources (
  id          serial primary key,
  name        text not null unique,
  kind        text not null,                     -- sec | wire | aggregator | macro | other
  alpha       double precision not null,
  beta        double precision not null,
  trust       double precision generated always as (alpha / (alpha + beta)) stored,
  enabled     boolean not null default true
);

create table news_items (
  id           bigserial primary key,
  source_id    integer not null references sources(id),
  url          text not null,
  headline     text not null,
  excerpt      text,
  published_at timestamptz not null,
  tickers      text[] not null default '{}',
  ingested_at  timestamptz not null default now(),
  dup_of       bigint references news_items(id),
  unique (url)
);
create index news_items_published_idx on news_items (published_at desc);

create table signals (
  id             bigserial primary key,
  news_item_id   bigint not null references news_items(id),
  ticker         text not null,
  event_type     text,
  direction      text,                           -- positive | negative | neutral
  materiality    integer check (materiality between 1 and 5),
  confidence     double precision,
  novelty        double precision,
  score          double precision,
  rationale      text,
  model          text,
  decision       text not null default 'pending', -- pending | approved | resized | rejected | skipped
  reject_reason  text,
  outcome_1d     double precision,
  outcome_3d     double precision,
  created_at     timestamptz not null default now()
);
create index signals_created_idx on signals (created_at desc);

create table trades (
  id              bigserial primary key,
  signal_id       bigint not null references signals(id),
  ticker          text not null,
  entry_order_id  text,
  exit_order_id   text,
  qty             double precision,
  entry_px        double precision,
  exit_px         double precision,
  opened_at       timestamptz,
  closed_at       timestamptz,
  exit_reason     text,
  pnl             double precision,
  pnl_vs_spy      double precision,
  due_by          timestamptz not null
);

create table trust_updates (
  id            bigserial primary key,
  source_id     integer not null references sources(id),
  signal_id     bigint references signals(id),
  trade_id      bigint references trades(id),    -- null if not traded
  outcome       text not null check (outcome in ('right', 'wrong')),
  alpha_before  double precision not null,
  alpha_after   double precision not null,
  beta_before   double precision not null,
  beta_after    double precision not null,
  at            timestamptz not null default now()
);

create table config_versions (
  version              serial primary key,
  settings_json        jsonb not null,
  standing_instructions text not null default '',
  effective_at         timestamptz not null default now(),
  source_email_id      bigint,                   -- FK added after emails exists
  note                 text
);

create table emails (
  id             bigserial primary key,
  message_id     text not null unique,
  from_addr      text not null,
  auth_result    text,
  subject        text,
  received_at    timestamptz not null default now(),
  classification text,
  action_taken   text,
  reply_id       text
);
alter table config_versions
  add constraint config_versions_email_fk foreign key (source_email_id) references emails(id);

create table risk_checks (
  id             bigserial primary key,
  signal_id      bigint not null references signals(id),
  rule_id        text not null,                  -- R1 .. R10
  passed         boolean not null,
  detail         text,
  config_version integer references config_versions(version),
  at             timestamptz not null default now()
);
create index risk_checks_signal_idx on risk_checks (signal_id);

create table reports (
  id         bigserial primary key,
  date       date not null,
  kind       text not null check (kind in ('daily', 'final')),
  html       text not null,
  sent_at    timestamptz,
  message_id text,
  unique (date, kind)
);

create table equity_snapshots (
  at              timestamptz primary key,
  equity          double precision not null,
  cash            double precision not null,
  positions_value double precision not null,
  spy_close       double precision
);

create table cost_events (
  id         bigserial primary key,
  at         timestamptz not null default now(),
  kind       text not null check (kind in ('llm', 'hosting', 'api')),
  model      text,
  tokens_in  integer,
  tokens_out integer,
  usd        double precision not null
);
create index cost_events_at_idx on cost_events (at);

create table families (
  id            serial primary key,
  name          text not null,
  share_pct     numeric(8,5) not null,
  contact_email text,
  token         text not null unique
);

create table job_runs (
  id          bigserial primary key,
  job         text not null,
  started_at  timestamptz not null default now(),
  finished_at timestamptz,
  status      text not null default 'running',   -- running | ok | error
  error       text
);
create index job_runs_job_idx on job_runs (job, started_at desc);

-- Seeds -------------------------------------------------------------------

-- F7 tiered priors: filings and wires Beta(6,4); aggregators Beta(5,5); new Beta(4,6).
insert into sources (name, kind, alpha, beta) values
  ('SEC EDGAR',            'sec',        6, 4),
  ('GlobeNewswire',        'wire',       6, 4),
  ('PR Newswire',          'wire',       6, 4),
  ('Business Wire',        'wire',       6, 4),
  ('Alpaca News (Benzinga)','aggregator', 5, 5),
  ('Federal Reserve',      'macro',      6, 4),
  ('BLS',                  'macro',      6, 4);

-- 14 equal families (1/14 = 7.14286%); editable. Tokens are 64 hex chars (two UUIDs).
insert into families (name, share_pct, token)
select 'Family ' || g, round(100.0 / 14, 5),
       replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '')
from generate_series(1, 14) g;

-- Version 1 config: PRD defaults. Edited only by new rows (never updated in place).
insert into config_versions (settings_json, standing_instructions, note) values (
  '{"position_cap_pct": 10, "entry_size_pct": 6, "trim_at_pct": 9.5, "cash_reserve_pct": 10,
    "max_hold_trading_days": 3, "stop_pct": -4, "take_profit_pct": 8, "min_price": 5,
    "min_avg_volume": 1000000, "max_gap_pct": 8, "entry_start_after_open_min": 15,
    "entry_stop_before_close_min": 30, "daily_roundtrip_target": 5, "paused": false,
    "report_time_et": "09:00"}'::jsonb,
  '', 'Initial PRD defaults');
