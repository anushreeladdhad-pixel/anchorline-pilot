import React from "react";
import { MarketClock, Ticker, Funnel, Section } from "./ui";
import { newsFeed, funnel, both } from "./db";

export type Feed = { headline: string; url: string; published_at: any; source: string; score: number | null; decision: string | null; ticker: string | null }[];

export function FeedView({ rows }: { rows: Feed }) {
  if (!rows.length) return <div className="mut rv">Waiting for the first news items.</div>;
  return (
    <div className="feed">
      {rows.map((r, i) => {
        const sc = r.score == null ? null : Number(r.score);
        const cls = sc == null ? "" : sc >= 0.3 ? "hi" : sc >= 0.2 ? "mid" : "";
        return (
          <div className="item" key={i} style={{ ["--i" as any]: i }}>
            <a href={r.url} target="_blank" rel="noreferrer">{r.headline}</a>
            <span className={"score " + cls}>{sc == null ? "unscored" : sc.toFixed(2)}</span>
            <div className="meta mut"><span className="chip">{r.source}</span>{r.ticker ? <span className="chip">{r.ticker}</span> : null}<span>{both(r.published_at)}</span>{r.decision && r.decision !== "pending" ? <span className="chip">{r.decision}</span> : null}</div>
          </div>
        );
      })}
    </div>
  );
}

export function Guardrails({ capOk, cashOk, dueOk }: { capOk: boolean; cashOk: boolean; dueOk: boolean }) {
  const rules: [string, boolean | null][] = [
    ["No stock above 10% of the portfolio", capOk],
    ["Cash never negative", cashOk],
    ["Every position sold within 3 trading days", dueOk],
    ["Every trade carries a checkable news link", null],
    ["Paper account only, checked at startup", null],
    ["Orders only through the risk gate, never the AI", null],
    ["Email and news text treated as untrusted data", null],
    ["Condition changes only from authenticated squad_1 mail", null],
  ];
  return (
    <div className="rules rv">
      {rules.map(([t, ok], i) => (
        <div key={t} className={"rule " + (ok === false ? "bad" : "")} style={{ ["--i" as any]: i }}>
          <span className="tick">{ok === false ? "!" : "✓"}</span>
          <span>{t}<div className="mut">{ok === null ? "Enforced in code" : ok ? "Holding now" : "Needs attention"}</div></span>
        </div>
      ))}
    </div>
  );
}

/** Live activity block used on the Summary and Karthik pages. */
export async function LivePanels({ guard }: { guard: { capOk: boolean; cashOk: boolean; dueOk: boolean } }) {
  const [feed, f] = await Promise.all([newsFeed(), funnel()]);
  return (
    <>
      <div className="grid2">
        <div><MarketClock /></div>
        <div className="clock rv"><span className="mut">Last 24 hours</span><b>{f.news} news items read</b><span className="mut">{f.scored} scored · {f.approved} approved · {f.traded} traded</span></div>
      </div>
      <Ticker items={(feed as any as Feed).map((x) => x.headline)} />
      <Section>Signal funnel, last 24 hours</Section>
      <Funnel steps={[{ label: "News read", n: f.news }, { label: "Scored by AI", n: f.scored }, { label: "Passed risk gate", n: f.approved }, { label: "Trades placed", n: f.traded }]} />
      <div className="grid2" style={{ marginTop: 6 }}>
        <div><Section>Live news feed</Section><FeedView rows={feed as any as Feed} /></div>
        <div><Section>Guardrails</Section><Guardrails {...guard} /></div>
      </div>
    </>
  );
}
