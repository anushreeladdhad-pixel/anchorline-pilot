-- 003: latest Alpaca positions mirrored by the worker every 5 minutes (read by the dashboard; Alpaca stays the source of truth).
create table positions_live (
  ticker         text primary key,
  qty            double precision not null,
  avg_entry_px   double precision not null,
  last_px        double precision not null,
  market_value   double precision not null,
  unrealized_pl  double precision not null,
  updated_at     timestamptz not null default now()
);
alter table positions_live enable row level security;
