import { Page, Card, Table, Curve, Section } from "../../lib/ui";
import { LivePanels } from "../../lib/panels";
import { liveState, trades, rejected, sources, trustHistory, configs, emails, costs, jobs, equityCurve, fmtMoney, fmtPct, both } from "../../lib/db";
export const dynamic = "force-dynamic";
export const maxDuration = 30;

export default async function Karthik() {
  const [s, tr, rej, src, th, cfg, em, cost, jb, curve] = await Promise.all([liveState(), trades(), rejected(), sources(), trustHistory(), configs(), emails(), costs(), jobs(), equityCurve()]);
  const ret = (s.equity / s.start - 1) * 100;
  const active = cfg[0];
  const dayCost = cost.filter((c) => c.day === cost[0]?.day).reduce((a, c) => a + c.usd, 0);
  return (
    <Page active="/karthik" title="Karthik: full view" sub={`Last snapshot ${both(s.at)}.`}>
      <div className="cards">
        <Card label="Equity" value={fmtMoney(s.equity)} />
        <Card label="Since start" value={fmtPct(ret)} cls={ret >= 0 ? "ok" : "bad"} />
        <Card label="Cash" value={fmtMoney(s.cash)} />
        <Card label="Trades vs target" value={`${s.roundTrips} of 20`} />
        <Card label="Cost, latest day" value={fmtMoney(dayCost)} />
        <Card label="Worker heartbeat" value={s.heartbeat ? both(s.heartbeat) : "none yet"} />
      </div>
      <LivePanels guard={{ capOk: s.positions.every((p) => p.mv / s.equity <= 0.1), cashOk: s.cash >= 0, dueOk: s.positions.every((p) => !p.due_by || new Date(p.due_by).getTime() > Date.now() - 20 * 60 * 1000) }} />
      <Section>Equity curve vs SPY</Section>
      <Curve pts={curve} />
      <Section>Open positions</Section>
      <Table head={["Ticker", "Qty", "Avg", "Last", "Weight", "P&L", "Exit due"]}
        rows={s.positions.map((p) => [p.ticker, p.qty, fmtMoney(p.avg), fmtMoney(p.last), ((p.mv / s.equity) * 100).toFixed(1) + "%", fmtMoney(p.pl), p.due_by ? both(p.due_by) : "–"])} />
      <Section>Trade log</Section>
      <Table head={["Opened", "Ticker", "Qty", "Entry", "Exit", "P&L", "Why and source"]}
        rows={tr.map((t) => [both(t.opened_at), t.ticker, t.qty, fmtMoney(t.entry_px), t.exit_px ? `${fmtMoney(t.exit_px)} (${t.exit_reason})` : "open", t.pnl == null ? "–" : fmtMoney(t.pnl),
          <details key={t.id}><summary>{t.headline}</summary>
            <div>{t.rationale}</div>
            <div className="mut">{t.source}, published {both(t.published_at)}, event {t.event_type}, score {Number(t.score).toFixed(2)}</div>
            <div><a href={t.url} target="_blank" rel="noreferrer">Source link</a></div>
            <div className="mut">Risk checks: {(t.checks || []).map((c: any) => `${c.rule} ${c.passed ? "pass" : "FAIL"}`).join(", ")}</div>
          </details>])} />
      <Section>Rejected signals</Section>
      <Table head={["When", "Ticker", "Score", "Reason", "News"]}
        rows={rej.map((r) => [both(r.created_at), r.ticker, Number(r.score).toFixed(2), r.reject_reason, <a key={r.url} href={r.url} target="_blank" rel="noreferrer">{r.headline}</a>])} />
      <Section>Source trust</Section>
      <Table head={["Source", "Kind", "Alpha", "Beta", "Trust"]} rows={src.map((x) => [x.name, x.kind, Number(x.alpha).toFixed(0), Number(x.beta).toFixed(0), Number(x.trust).toFixed(3)])} />
      <Table head={["When", "Source", "Signal", "Outcome", "Trust before", "Trust after"]}
        rows={th.map((u) => [both(u.at), u.name, u.signal_id, u.outcome, (u.alpha_before / (u.alpha_before + u.beta_before)).toFixed(3), (u.alpha_after / (u.alpha_after + u.beta_after)).toFixed(3)])} />
      <Section>Conditions in force</Section>
      <pre className="rv">{JSON.stringify(active?.settings_json, null, 2)}</pre>
      {active?.standing_instructions ? <p><b>Standing instructions:</b> {active.standing_instructions}</p> : null}
      <Table head={["Version", "Effective", "Note"]} rows={cfg.map((c) => [c.version, both(c.effective_at), c.note])} />
      <Section>Email log</Section>
      <Table head={["Received", "From", "Subject", "Class", "Action"]} rows={em.map((e) => [both(e.received_at), e.from_addr, e.subject, e.classification, String(e.action_taken || "").slice(0, 60)])} />
      <Section>Daily cost</Section>
      <Table head={["Day (ET)", "Kind", "USD"]} rows={cost.map((c) => [c.day, c.kind, fmtMoney(c.usd)])} />
      <Section>Job health</Section>
      <Table head={["Job", "Last run", "Status", "Error"]} rows={jb.map((j) => [j.job, both(j.started_at), <span key={j.job} className={j.status === "ok" ? "ok" : j.status === "error" ? "bad" : ""}>{j.status}</span>, (j.error || "").slice(0, 120)])} />
    </Page>
  );
}
