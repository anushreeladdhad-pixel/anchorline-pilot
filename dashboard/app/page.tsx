import { Page, Card, Section } from "../lib/ui";
import { LivePanels } from "../lib/panels";
import { liveState, fmtMoney, fmtPct } from "../lib/db";
export const dynamic = "force-dynamic";
export const maxDuration = 30;

const steps: [string, string, string][] = [
  ["01", "Read the news", "Alpaca news, SEC filings and press-release wires are pulled in all day and de-duplicated."],
  ["02", "Score it", "An AI reads each story and rates the event, direction, materiality and confidence. It can never place an order."],
  ["03", "Risk gate", "A plain-code gate checks 10 rules: position cap, cash, timing window, trust in the source, and more."],
  ["04", "Trade and protect", "Approved ideas become paper orders with a stop and a target, each tied to a checkable news link."],
  ["05", "Learn", "After each outcome, the trust in that news source is updated so good sources count for more."],
];

export default async function Home() {
  const s = await liveState();
  const ret = (s.equity / s.start - 1) * 100;
  return (
    <Page active="/" title="News-driven trading pilot" sub="An autonomous agent trades a $100,000 Alpaca paper account from live news. No real money.">
      <div className="cards">
        <Card label="Portfolio value" value={fmtMoney(s.equity)} />
        <Card label="Return since start" value={fmtPct(ret)} cls={ret >= 0 ? "ok" : "bad"} />
        <Card label="Open positions" value={String(s.positions.length)} />
        <Card label="Round trips" value={`${s.roundTrips} of 20`} />
      </div>
      <LivePanels guard={{ capOk: s.positions.every((p) => p.mv / s.equity <= 0.1), cashOk: s.cash >= 0, dueOk: true }} />
      <Section>How it works</Section>
      <div className="steps rv">
        {steps.map(([n, t, d], i) => (
          <div className="step" key={n} style={{ ["--i" as any]: i }}>
            <span className="sn">{n}</span><b>{t}</b><span className="mut">{d}</span>
          </div>
        ))}
      </div>
      <Section>Views</Section>
      <ul className="views">
        <li><a href="/karthik">Karthik</a><div className="mut" style={{ marginTop: 6 }}>Full view for the investment head: every trade with its news link, risk checks, source trust, conditions, emails, costs and job health.</div></li>
        <li><a href="/summary">Summary</a><div className="mut" style={{ marginTop: 6 }}>One-screen read for the owner: value, returns versus SPY, round trips and whether every rule held.</div></li>
        <li><a href="/demo">Preview</a><div className="mut" style={{ marginTop: 6 }}>Sample data only, to show how the dashboard looks once trades are flowing.</div></li>
      </ul>
      <p className="mut rv">Read-only. This site shows no keys and cannot place orders.</p>
    </Page>
  );
}
