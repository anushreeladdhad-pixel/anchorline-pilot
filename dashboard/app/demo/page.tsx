import { Page, Card, Table, Curve, Section, Funnel, MarketClock, Ticker } from "../../lib/ui";
import { FeedView, Guardrails } from "../../lib/panels";
export const metadata = { robots: { index: false, follow: false } };

// Every number and name on this page is invented sample data for design preview only.
// It is not read from, and never written to, the pilot database.
const pts = Array.from({ length: 60 }, (_, i) => {
  const at = new Date(Date.UTC(2026, 11, 14, 14, 0) + i * 3 * 3600 * 1000);
  return { at, equity: 100000 * (1 + 0.0009 * i + 0.004 * Math.sin(i / 3.2)), spy: 5800 * (1 + 0.0004 * i + 0.003 * Math.sin(i / 4.5)) };
});
const feed = [
  ["Example Corp raises full-year outlook after strong quarter", "Sample wire", "EXMP", 0.52, "approved"],
  ["Sample Bio reports trial results ahead of schedule", "Sample wire", "SMPB", 0.41, "approved"],
  ["Demo Motors announces unexpected CEO departure", "Sample filings", "DEMO", 0.36, "rejected"],
  ["Placeholder Energy signs multi-year supply agreement", "Sample wire", "PLCE", 0.27, "skipped"],
  ["Test Retail cuts guidance on weak demand", "Sample wire", "TSTR", 0.12, "skipped"],
].map(([headline, source, ticker, score, decision], i) => ({ headline: headline as string, url: "#", published_at: new Date(Date.UTC(2026, 11, 15, 15 - i)), source: source as string, ticker: ticker as string, score: score as number, decision: decision as string }));

export default function Demo() {
  return (
    <Page active="/demo" title="Design preview" sub="Sample data only.">
      <div className="banner">SAMPLE DATA. Nothing on this page is real: the names, prices and trades are invented to preview the design. The live pages are Karthik and Summary.</div>
      <div className="cards">
        <Card label="Portfolio value" value="$103,418.20" />
        <Card label="Return since start" value="+3.42%" cls="ok" />
        <Card label="Return today" value="+0.61%" cls="ok" />
        <Card label="Return vs SPY" value="+1.18%" />
        <Card label="Round trips done" value="12 of 20" />
        <Card label="Best trade" value="EXMP $912.40" />
        <Card label="Worst trade" value="TSTR -$214.10" />
      </div>
      <div className="grid2"><div><MarketClock /></div><div className="clock rv"><span className="mut">Last 24 hours</span><b>86 news items read</b><span className="mut">41 scored · 6 approved · 4 traded</span></div></div>
      <Ticker items={feed.map((f) => f.headline)} />
      <Section>Equity curve vs SPY</Section>
      <Curve pts={pts} />
      <Section>Signal funnel, last 24 hours</Section>
      <Funnel steps={[{ label: "News read", n: 86 }, { label: "Scored by AI", n: 41 }, { label: "Passed risk gate", n: 6 }, { label: "Trades placed", n: 4 }]} />
      <div className="grid2" style={{ marginTop: 6 }}>
        <div><Section>Live news feed</Section><FeedView rows={feed} /></div>
        <div><Section>Guardrails</Section><Guardrails capOk cashOk dueOk /></div>
      </div>
      <Section>Open positions</Section>
      <Table head={["Ticker", "Qty", "Avg", "Last", "Weight", "P&L"]} rows={[["EXMP", 140, "$48.20", "$51.10", "6.9%", <span key="a" className="ok">$406.00</span>], ["SMPB", 220, "$22.75", "$23.90", "5.1%", <span key="b" className="ok">$253.00</span>]]} />
    </Page>
  );
}
