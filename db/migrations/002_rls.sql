-- 002: Supabase exposes public tables through its REST API. Turn on row level security
-- with NO policies, so the anon key can read nothing (family tokens must not leak).
-- The worker uses a direct DB connection / service role, which bypasses RLS.
-- The dashboard reads server-side only; its read-only access is defined in Milestone 4.
alter table sources           enable row level security;
alter table news_items        enable row level security;
alter table signals           enable row level security;
alter table trades            enable row level security;
alter table trust_updates     enable row level security;
alter table config_versions   enable row level security;
alter table emails            enable row level security;
alter table risk_checks       enable row level security;
alter table reports           enable row level security;
alter table equity_snapshots  enable row level security;
alter table cost_events       enable row level security;
alter table families          enable row level security;
alter table job_runs          enable row level security;

-- Record migrations already applied, so app/migrate.py does not re-run 001 here.
create table if not exists schema_migrations (name text primary key, applied_at timestamptz not null default now());
alter table schema_migrations enable row level security;
insert into schema_migrations (name) values ('001_init.sql'), ('002_rls.sql') on conflict do nothing;
