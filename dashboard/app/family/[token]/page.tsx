import { notFound } from "next/navigation";
import { Page, Card, Table, Section } from "../../../lib/ui";
import { family, liveState, trades, fmtMoney, fmtPct, both } from "../../../lib/db";
export const dynamic = "force-dynamic";
export const metadata = { robots: { index: false, follow: false } };

export default async function Family({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const f = (await family(token))[0];
  if (!f) notFound();
  const share = Number(f.share_pct) / 100;
  const [s, t] = await Promise.all([liveState(), trades(30)]);
  const value = s.equity * share, start = s.start * share, pl = value - start;
  return (
    <Page title={`${f.name}: your share of the pilot`} sub={`Your share is ${(share * 100).toFixed(2)}% of the paper portfolio.`}>
      <div className="cards">
        <Card label="Value today" value={fmtMoney(value)} />
        <Card label="Starting value" value={fmtMoney(start)} />
        <Card label="Profit or loss" value={`${fmtMoney(pl)} (${fmtPct((value / start - 1) * 100)})`} cls={pl >= 0 ? "ok" : "bad"} />
      </div>
      <Section>What your share holds</Section>
      <Table head={["Stock", "Your shares", "Your value", "Profit or loss"]}
        rows={[...s.positions.map((p) => [p.ticker, (p.qty * share).toFixed(2), fmtMoney(p.mv * share), fmtMoney(p.pl * share)]),
               [<i key="c">Cash</i>, "", fmtMoney(s.cash * share), ""]]} />
      <Section>Recent trades</Section>
      <Table head={["When", "What happened"]}
        rows={t.map((x) => [both(x.closed_at || x.opened_at),
          x.closed_at ? `Sold ${x.ticker} after ${x.exit_reason}. Result for the whole portfolio: ${fmtMoney(Number(x.pnl))}. Reason we bought: ${x.rationale}`
                      : `Bought ${x.ticker} because: ${x.rationale}`])} />
    </Page>
  );
}
