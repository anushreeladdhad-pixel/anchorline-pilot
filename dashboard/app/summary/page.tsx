import { Page, Card } from "../../lib/ui";
import { LivePanels } from "../../lib/panels";
import { liveState, trades, equityCurve, fmtMoney, fmtPct } from "../../lib/db";
export const dynamic = "force-dynamic";
export const maxDuration = 30;

export default async function Summary() {
  const [s, t, curve] = await Promise.all([liveState(), trades(500), equityCurve()]);
  const ret = (s.equity / s.start - 1) * 100, today = (s.equity / s.prev - 1) * 100;
  const spyFirst = curve.find((c) => c.spy)?.spy, spyLast = [...curve].reverse().find((c) => c.spy)?.spy;
  const spyRet = spyFirst && spyLast ? (spyLast / spyFirst - 1) * 100 : null;
  const closed = t.filter((x) => x.closed_at && x.pnl != null).sort((a, b) => Number(b.pnl) - Number(a.pnl));
  const overCap = s.positions.filter((p) => p.mv / s.equity > 0.1);
  const overdue = s.positions.filter((p) => p.due_by && new Date(p.due_by).getTime() < Date.now() - 20 * 60 * 1000);
  const ok = s.cash >= 0 && overCap.length === 0 && overdue.length === 0;
  return (
    <Page active="/summary" title="Summary" sub="Anchorline Capital pilot, paper account.">
      <h2 className={"rv " + (ok ? "ok" : "bad")}>{ok ? "All rules held." : "Rule check needs attention: " + [overCap.length ? "a position is above 10%" : "", overdue.length ? "a position is past its exit date" : "", s.cash < 0 ? "cash is negative" : ""].filter(Boolean).join(", ")}</h2>
      <div className="cards">
        <Card label="Portfolio value" value={fmtMoney(s.equity)} />
        <Card label="Return since start" value={fmtPct(ret)} cls={ret >= 0 ? "ok" : "bad"} />
        <Card label="Return today" value={fmtPct(today)} cls={today >= 0 ? "ok" : "bad"} />
        <Card label="Return vs SPY" value={spyRet == null ? "–" : fmtPct(ret - spyRet)} />
        <Card label="Round trips done" value={`${s.roundTrips} of 20`} />
        <Card label="Best trade" value={closed[0] ? `${closed[0].ticker} ${fmtMoney(Number(closed[0].pnl))}` : "–"} />
        <Card label="Worst trade" value={closed.length ? `${closed[closed.length - 1].ticker} ${fmtMoney(Number(closed[closed.length - 1].pnl))}` : "–"} />
      </div>
      <LivePanels guard={{ capOk: overCap.length === 0, cashOk: s.cash >= 0, dueOk: overdue.length === 0 }} />
    </Page>
  );
}
