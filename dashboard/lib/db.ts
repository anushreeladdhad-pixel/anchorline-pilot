// Read-only data layer. Only SELECT statements exist in this file. Runs on the server only.
import postgres from "postgres";

// Serverless: use the pooler in transaction mode (port 6543) so many short-lived instances share few DB connections.
// The worker keeps the session-mode URL; only the dashboard is switched here.
const url = (process.env.DATABASE_URL || "").replace("postgresql+psycopg://", "postgresql://").replace(".pooler.supabase.com:5432/", ".pooler.supabase.com:6543/");
const make = () => postgres(url, { max: 3, idle_timeout: 5, max_lifetime: 120, connect_timeout: 10, prepare: false, ssl: "require" });
let client: ReturnType<typeof make> = make();
/** Throw away a connection that went stale while the serverless function was frozen. */
let lastReset = 0;
function resetClient() {
  if (Date.now() - lastReset < 3000) return;   // parallel queries must not keep destroying each other's connection
  lastReset = Date.now();
  const old = client; client = make();
  try { old.end({ timeout: 0 }).catch(() => {}); } catch {}
}
// One cheap query checks (and if needed replaces) the connection before a page fans out many queries.
let warmP: Promise<void> | null = null, warmAt = 0;
function warm(): Promise<void> {
  if (!warmP || Date.now() - warmAt > 20_000) {
    warmAt = Date.now();
    warmP = (async () => {
      for (let i = 0; i < 3; i++) {
        try { await Promise.race([(client as any)`select 1`, new Promise((_, rej) => setTimeout(() => rej(new Error("warm timeout")), 4000))]); return; }
        catch { lastReset = 0; resetClient(); }
      }
    })();
  }
  return warmP;
}
// `sql` always points at the current client, so a reset is picked up everywhere.
export const sql: ReturnType<typeof make> = new Proxy((() => {}) as any, {
  apply: (_t, _this, args) => (client as any)(...args),
  get: (_t, k) => (client as any)[k],
});
// A failed query must never crash the function; pages handle the error themselves.
if (typeof process !== "undefined" && !(globalThis as any).__rej) { (globalThis as any).__rej = true; process.on("unhandledRejection", () => {}); }

// Short in-memory cache that also shares in-flight queries, so many simultaneous visitors cost one DB round-trip.
const TTL_MS = 15_000;
const memo = new Map<string, { at: number; p: Promise<any> }>();
function cached<A extends any[], R>(name: string, fn: (...a: A) => Promise<R>) {
  return (...a: A): Promise<R> => {
    const key = name + JSON.stringify(a);
    const hit = memo.get(key);
    if (hit && Date.now() - hit.at < TTL_MS) return hit.p;
    const attempt = () => Promise.race([warm().then(() => fn(...a)), new Promise<never>((_, rej) => setTimeout(() => rej(new Error("db timeout")), 7000))]);
    const p = attempt().catch(() => { resetClient(); return attempt(); }).catch((e) => { memo.delete(key); if (hit) return hit.p; throw e; });
    memo.set(key, { at: Date.now(), p });
    return p;
  };
}

export const fmtMoney = (n: number | null | undefined) =>
  n == null ? "–" : (n < 0 ? "-" : "") + "$" + Math.abs(Number(n)).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const fmtPct = (n: number | null | undefined) => (n == null ? "–" : (n >= 0 ? "+" : "") + Number(n).toFixed(2) + "%");

export function both(d: Date | string | null | undefined): string {
  if (!d) return "–";
  const t = new Date(d);
  const f = (tz: string) => t.toLocaleString("en-GB", { timeZone: tz, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
  return `${f("Asia/Kolkata")} IST / ${f("America/New_York").slice(-5)} ET`;
}

async function _equityCurve() {
  const rows = await sql`select at, equity, spy_close from equity_snapshots order by at`;
  return rows.map((r) => ({ at: r.at as Date, equity: Number(r.equity), spy: r.spy_close == null ? null : Number(r.spy_close) }));
}

async function _liveState() {
  const [snap] = await sql`select at, equity, cash, positions_value from equity_snapshots order by at desc limit 1`;
  const positions = await sql`select p.ticker, p.qty, p.avg_entry_px, p.last_px, p.market_value, p.unrealized_pl, t.due_by, t.id trade_id
    from positions_live p left join trades t on t.ticker = p.ticker and t.closed_at is null order by p.market_value desc`;
  const first = await sql`select equity from equity_snapshots order by at limit 1`;
  const dayStart = await sql`select equity from equity_snapshots where at < (date_trunc('day', now() at time zone 'America/New_York') at time zone 'America/New_York') order by at desc limit 1`;
  const rt = await sql`select count(*)::int n from trades where closed_at is not null`;
  const heartbeat = await sql`select max(finished_at) at from job_runs where job = 'heartbeat' and status = 'ok'`;
  return {
    equity: snap ? Number(snap.equity) : 100000, cash: snap ? Number(snap.cash) : 100000, at: snap?.at as Date | undefined,
    start: first[0] ? Number(first[0].equity) : 100000, prev: dayStart[0] ? Number(dayStart[0].equity) : (first[0] ? Number(first[0].equity) : 100000),
    positions: positions.map((p) => ({ ticker: p.ticker as string, due_by: p.due_by as Date | null, qty: Number(p.qty), avg: Number(p.avg_entry_px), last: Number(p.last_px), mv: Number(p.market_value), pl: Number(p.unrealized_pl) })),
    roundTrips: rt[0].n as number, heartbeat: heartbeat[0]?.at as Date | undefined,
  };
}

async function _trades(limit = 200) {
  return sql`select t.id, t.ticker, t.qty, t.entry_px, t.exit_px, t.opened_at, t.closed_at, t.exit_reason, t.pnl, t.due_by,
      s.id signal_id, s.event_type, s.score, s.rationale, n.headline, n.url, n.published_at, src.name source,
      (select json_agg(json_build_object('rule', r.rule_id, 'passed', r.passed, 'detail', r.detail) order by r.id) from risk_checks r where r.signal_id = s.id) checks
    from trades t join signals s on s.id = t.signal_id join news_items n on n.id = s.news_item_id join sources src on src.id = n.source_id
    order by t.opened_at desc nulls last limit ${limit}`;
}

const _rejected = () => sql`select s.ticker, s.score, s.decision, s.reject_reason, s.created_at, n.headline, n.url
  from signals s join news_items n on n.id = s.news_item_id where s.decision in ('rejected','skipped') order by s.created_at desc limit 40`;
const _sources = () => sql`select name, kind, alpha, beta, trust from sources order by name`;
const _trustHistory = () => sql`select so.name, tu.outcome, tu.signal_id, tu.alpha_before, tu.alpha_after, tu.beta_before, tu.beta_after, tu.at
  from trust_updates tu join sources so on so.id = tu.source_id order by tu.at desc limit 30`;
const _configs = () => sql`select version, settings_json, standing_instructions, effective_at, note from config_versions order by version desc`;
const _emails = () => sql`select received_at, from_addr, subject, classification, action_taken from emails where classification is distinct from 'noise' order by received_at desc limit 40`;
const _costs = () => sql`select to_char(date_trunc('day', at at time zone 'America/New_York'), 'YYYY-MM-DD') as day, kind, sum(usd)::float usd from cost_events group by 1, 2 order by 1 desc limit 30`;
const _jobs = () => sql`select distinct on (job) job, started_at, status, error from job_runs order by job, started_at desc`;
const _family = (token: string) => sql`select id, name, share_pct from families where token = ${token}`;

const _newsFeed = () => sql`select n.headline, n.url, n.published_at, n.tickers, src.name source,
    (select s.score from signals s where s.news_item_id = n.id order by s.score desc nulls last limit 1) score,
    (select s.decision from signals s where s.news_item_id = n.id order by s.score desc nulls last limit 1) decision,
    (select s.ticker from signals s where s.news_item_id = n.id order by s.score desc nulls last limit 1) ticker
  from news_items n join sources src on src.id = n.source_id where n.dup_of is null order by n.ingested_at desc limit 14`;

async function _funnel() {
  const [a] = await sql`select
    (select count(*)::int from news_items where ingested_at > now() - interval '24 hours') news,
    (select count(*)::int from signals where created_at > now() - interval '24 hours' and score is not null) scored,
    (select count(*)::int from signals where created_at > now() - interval '24 hours' and decision in ('approved','resized')) approved,
    (select count(*)::int from trades where opened_at > now() - interval '24 hours') traded`;
  return a as { news: number; scored: number; approved: number; traded: number };
}

export const equityCurve = cached("equityCurve", _equityCurve);
export const liveState = cached("liveState", _liveState);
export const trades = cached("trades", _trades);
export const rejected = cached("rejected", _rejected);
export const sources = cached("sources", _sources);
export const trustHistory = cached("trustHistory", _trustHistory);
export const configs = cached("configs", _configs);
export const emails = cached("emails", _emails);
export const costs = cached("costs", _costs);
export const jobs = cached("jobs", _jobs);
export const family = cached("family", _family);
export const newsFeed = cached("newsFeed", _newsFeed);
export const funnel = cached("funnel", _funnel);
