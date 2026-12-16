import { Page } from "../lib/ui";
export const dynamic = "force-dynamic";
export default function Home() {
  return (
    <Page active="/" title="News-driven trading pilot" sub="An autonomous agent trades a $100,000 Alpaca paper account from live news. No real money.">
      <h2 className="rv">Views</h2>
      <ul className="views">
        <li><a href="/karthik">Karthik</a><div className="mut" style={{ marginTop: 6 }}>Full view for the investment head: every trade with its news link, risk checks, source trust, conditions, emails, costs and job health.</div></li>
        <li><a href="/summary">Summary</a><div className="mut" style={{ marginTop: 6 }}>One-screen read for the owner: value, returns versus SPY, round trips and whether every rule held.</div></li>
        <li><span style={{ fontWeight: 600, fontSize: 16 }}>Family view</span><div className="mut" style={{ marginTop: 6 }}>Each family has its own private link, <span className="chip">/family/&lt;token&gt;</span>, showing only their share.</div></li>
      </ul>
      <p className="mut rv">Read-only. This site shows no keys and cannot place orders.</p>
    </Page>
  );
}
