import { Page } from "../lib/ui";
export const dynamic = "force-dynamic";
export default function Home() {
  return (
    <Page title="Anchorline Capital: news-driven trading pilot" sub="Paper account only. No real money.">
      <h2>Views</h2>
      <ul>
        <li><a href="/karthik">/karthik</a>: full view for the investment head: every trade with its news link, risk checks, source trust, conditions, emails, costs and job health.</li>
        <li><a href="/summary">/summary</a>: one-screen read for the owner.</li>
        <li>/family/&lt;token&gt;: each family's own share. The link is private to that family.</li>
      </ul>
      <p className="mut">Read-only. This page shows no keys and cannot place orders.</p>
    </Page>
  );
}
