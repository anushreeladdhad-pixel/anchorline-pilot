import React from "react";

export const css = `
:root{--ink:#111;--mut:#667;--line:#e3e3e8;--bg:#fafafb;--ok:#0a7d3c;--bad:#b3261e}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 -apple-system,system-ui,Segoe UI,Roboto,sans-serif;color:var(--ink);background:var(--bg)}
main{max-width:1100px;margin:0 auto;padding:20px}h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:28px 0 8px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line)}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;font-size:13px}
th{background:#f3f3f6;font-weight:600}.num{text-align:right;font-variant-numeric:tabular-nums}.cards{display:flex;gap:12px;flex-wrap:wrap}
.card{background:#fff;border:1px solid var(--line);padding:12px 16px;min-width:170px}.card b{display:block;font-size:20px}.mut{color:var(--mut);font-size:12px}
.ok{color:var(--ok)}.bad{color:var(--bad)}a{color:#1a4fd6}details summary{cursor:pointer}nav a{margin-right:14px}
`;

export function Page({ title, sub, children }: { title: string; sub?: string; children: React.ReactNode }) {
  return (
    <main>
      <meta httpEquiv="refresh" content="60" />
      <style dangerouslySetInnerHTML={{ __html: css }} />
      <nav><a href="/">Home</a><a href="/karthik">Karthik</a><a href="/summary">Summary</a></nav>
      <h1>{title}</h1>
      <div className="mut">{sub} Refreshes every 60 seconds. Times shown in IST and ET.</div>
      {children}
    </main>
  );
}

export const Card = ({ label, value, cls }: { label: string; value: string; cls?: string }) => (
  <div className="card"><span className="mut">{label}</span><b className={cls}>{value}</b></div>
);

export function Table({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) {
  return (
    <table>
      <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.length ? rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>) : <tr><td colSpan={head.length} className="mut">Nothing yet.</td></tr>}</tbody>
    </table>
  );
}

export function Curve({ pts }: { pts: { at: Date; equity: number; spy: number | null }[] }) {
  if (pts.length < 2) return <div className="mut">The equity curve appears after the first market-hours snapshots.</div>;
  const W = 1000, H = 220, pad = 30;
  const e0 = pts[0].equity, s0 = pts.find((p) => p.spy)?.spy || null;
  const ei = pts.map((p) => (p.equity / e0) * 100);
  const si = pts.map((p) => (p.spy && s0 ? (p.spy / s0) * 100 : null));
  const all = [...ei, ...(si.filter((x) => x != null) as number[])];
  const lo = Math.min(...all) - 0.2, hi = Math.max(...all) + 0.2;
  const x = (i: number) => pad + (i / (pts.length - 1)) * (W - 2 * pad);
  const y = (v: number) => H - pad - ((v - lo) / (hi - lo)) * (H - 2 * pad);
  const line = (arr: (number | null)[]) => arr.map((v, i) => (v == null ? "" : `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`)).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", background: "#fff", border: "1px solid var(--line)" }}>
      <path d={line(ei)} stroke="#111" fill="none" strokeWidth="2" />
      <path d={line(si)} stroke="#e0793a" fill="none" strokeWidth="1.5" strokeDasharray="4 3" />
      <text x={pad} y={14} fontSize="11" fill="#111">Portfolio (indexed to 100)  — black</text>
      <text x={pad + 260} y={14} fontSize="11" fill="#e0793a">SPY (indexed to 100)  — orange dashed</text>
      <text x={W - pad} y={H - 8} fontSize="10" textAnchor="end" fill="#667">{both(pts[0].at)} to {both(pts[pts.length - 1].at)}</text>
    </svg>
  );
}
function both(d: Date) {
  return new Date(d).toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
}
