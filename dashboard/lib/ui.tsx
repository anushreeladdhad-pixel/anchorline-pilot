import React from "react";
import { Refresher, CountUp, Reveal, MarketClock, Ticker, Funnel } from "./client";
export { MarketClock, Ticker, Funnel };

export const css = `
:root{--bg:#070b12;--bg2:#0d1420;--panel:rgba(255,255,255,.04);--panel2:rgba(255,255,255,.07);--line:rgba(255,255,255,.09);
--ink:#eef2f8;--mut:#8a97ab;--ok:#34d399;--bad:#fb7185;--acc:#60a5fa;--acc2:#a78bfa;--warn:#fbbf24}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font:14px/1.55 Inter,-apple-system,system-ui,Segoe UI,Roboto,sans-serif;color:var(--ink);background:var(--bg);min-height:100vh;overflow-x:hidden;-webkit-font-smoothing:antialiased}
body:before,body:after{content:"";position:fixed;z-index:-1;border-radius:50%;filter:blur(90px);opacity:.35;pointer-events:none}
body:before{width:520px;height:520px;background:#2563eb;top:-160px;left:-120px;animation:drift1 22s ease-in-out infinite alternate}
body:after{width:460px;height:460px;background:#7c3aed;bottom:-160px;right:-100px;animation:drift2 26s ease-in-out infinite alternate}
@keyframes drift1{to{transform:translate(160px,120px) scale(1.15)}}
@keyframes drift2{to{transform:translate(-140px,-100px) scale(1.2)}}
main{max-width:1180px;margin:0 auto;padding:0 22px 70px}
nav.top{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:6px;padding:14px 0;margin-bottom:8px;backdrop-filter:blur(14px);background:linear-gradient(var(--bg) 40%,transparent)}
.brand{font-weight:700;letter-spacing:.02em;margin-right:auto;display:flex;align-items:center;gap:9px}
.brand .mark{width:26px;height:26px;border-radius:8px;background:linear-gradient(135deg,var(--acc),var(--acc2));display:grid;place-items:center;font-size:14px;box-shadow:0 0 22px rgba(96,165,250,.5)}
nav.top a{color:var(--mut);text-decoration:none;padding:7px 13px;border-radius:999px;transition:.25s;font-weight:500}
nav.top a:hover{color:var(--ink);background:var(--panel2)}
nav.top a.on{color:var(--ink);background:var(--panel2);box-shadow:inset 0 0 0 1px var(--line)}
.hero{padding:26px 0 8px;animation:up .8s cubic-bezier(.2,.8,.2,1) both}
h1{font-size:clamp(26px,4vw,40px);margin:0 0 8px;letter-spacing:-.02em;line-height:1.1;background:linear-gradient(90deg,#fff,#9db8ff 60%,#c4b5fd);-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:var(--mut);max-width:760px}
.live{display:inline-flex;align-items:center;gap:7px;margin-top:12px;font-size:12px;color:var(--mut);padding:4px 11px;border-radius:999px;border:1px solid var(--line);background:var(--panel)}
.pulse{width:8px;height:8px;border-radius:50%;background:var(--ok);display:inline-block;animation:pulse 1.8s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(52,211,153,.7)}70%{box-shadow:0 0 0 9px rgba(52,211,153,0)}100%{box-shadow:0 0 0 0 rgba(52,211,153,0)}}
@keyframes up{from{opacity:0;transform:translateY(18px)}to{opacity:1;transform:none}}
h2{font-size:13px;margin:38px 0 12px;text-transform:uppercase;letter-spacing:.14em;color:var(--mut);display:flex;align-items:center;gap:12px;font-weight:600}
h2:after{content:"";flex:1;height:1px;background:linear-gradient(90deg,var(--line),transparent)}
h2.ok{color:var(--ok);text-transform:none;letter-spacing:0;font-size:18px}h2.bad{color:var(--bad);text-transform:none;letter-spacing:0;font-size:18px}
.rv{opacity:0;transform:translateY(22px);transition:opacity .7s cubic-bezier(.2,.8,.2,1),transform .7s cubic-bezier(.2,.8,.2,1)}
.rv.in{opacity:1;transform:none}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin-top:20px}
.card{position:relative;overflow:hidden;background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px 18px;backdrop-filter:blur(8px);
animation:up .7s cubic-bezier(.2,.8,.2,1) both;transition:transform .3s,border-color .3s,box-shadow .3s}
.card:nth-child(1){animation-delay:.05s}.card:nth-child(2){animation-delay:.12s}.card:nth-child(3){animation-delay:.19s}.card:nth-child(4){animation-delay:.26s}
.card:nth-child(5){animation-delay:.33s}.card:nth-child(6){animation-delay:.4s}.card:nth-child(7){animation-delay:.47s}
.card:hover{transform:translateY(-4px);border-color:rgba(96,165,250,.45);box-shadow:0 14px 40px -14px rgba(96,165,250,.45)}
.card:before{content:"";position:absolute;inset:0;background:linear-gradient(110deg,transparent 30%,rgba(255,255,255,.08) 50%,transparent 70%);transform:translateX(-120%);transition:transform .9s}
.card:hover:before{transform:translateX(120%)}
.card .mut{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.1em}
.card b{display:block;font-size:24px;margin-top:6px;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
.mut{color:var(--mut);font-size:12px}.ok{color:var(--ok)}.bad{color:var(--bad)}
.tablewrap{border:1px solid var(--line);border-radius:16px;overflow:auto;background:var(--panel);max-width:100%}
table{width:100%;border-collapse:collapse}
th,td{padding:10px 14px;text-align:left;vertical-align:top;font-size:13px;border-bottom:1px solid var(--line)}
th{position:sticky;top:0;color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:.1em;font-weight:600;background:rgba(13,20,32,.9);backdrop-filter:blur(6px)}
tbody tr{transition:background .2s}tbody tr:hover{background:var(--panel2)}tbody tr:last-child td{border-bottom:0}
.num{text-align:right;font-variant-numeric:tabular-nums}
a{color:var(--acc);text-decoration:none;border-bottom:1px solid transparent;transition:.2s}a:hover{border-color:var(--acc)}
details summary{cursor:pointer;list-style:none;color:var(--ink);transition:color .2s}details summary::-webkit-details-marker{display:none}
details summary:before{content:"▸";display:inline-block;margin-right:8px;color:var(--acc);transition:transform .25s}
details[open] summary:before{transform:rotate(90deg)}details[open]>*:not(summary){animation:up .4s both}
details>div{margin-top:6px}
pre{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px;overflow:auto;color:#c7d2e6;font-size:12px}
.curve{border:1px solid var(--line);border-radius:16px;background:var(--panel);padding:10px 12px}
.curve .draw{stroke-dasharray:var(--len);stroke-dashoffset:var(--len);animation:draw 2.2s .3s cubic-bezier(.4,0,.2,1) forwards}
.curve .fade{opacity:0;animation:fadein 1.2s 1.8s forwards}
@keyframes draw{to{stroke-dashoffset:0}}@keyframes fadein{to{opacity:1}}
.legend{display:flex;gap:18px;font-size:12px;color:var(--mut);padding:4px 6px 8px}
.legend i{display:inline-block;width:18px;height:3px;border-radius:2px;margin-right:7px;vertical-align:middle}
ul.views{list-style:none;padding:0;display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}
ul.views li{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:18px;transition:.3s;animation:up .7s both}
ul.views li:nth-child(2){animation-delay:.1s}ul.views li:nth-child(3){animation-delay:.2s}
ul.views li:hover{transform:translateY(-5px);border-color:rgba(167,139,250,.5);box-shadow:0 18px 44px -16px rgba(167,139,250,.5)}
ul.views a{font-weight:600;font-size:16px}
.chip{display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;background:var(--panel2);border:1px solid var(--line)}

.clock{display:flex;flex-direction:column;gap:4px;background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px 18px;margin-top:14px}
.clock b{font-size:22px;font-variant-numeric:tabular-nums;display:flex;align-items:center;gap:10px}.clock.open{border-color:rgba(52,211,153,.4);box-shadow:0 0 40px -18px rgba(52,211,153,.7)}
.ticker{overflow:hidden;border:1px solid var(--line);border-radius:999px;background:var(--panel);margin-top:18px;mask-image:linear-gradient(90deg,transparent,#000 6%,#000 94%,transparent)}
.ticker .track{display:inline-flex;gap:36px;white-space:nowrap;padding:9px 0;animation:marq 70s linear infinite;color:var(--mut);font-size:12.5px}
.ticker:hover .track{animation-play-state:paused}.ticker span{flex:none}@keyframes marq{to{transform:translateX(-50%)}}
.funnel{display:grid;gap:12px;background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:18px}
.frow{display:grid;grid-template-columns:150px 1fr 60px;gap:14px;align-items:center}.flabel{color:var(--mut);font-size:13px}
.fbar{height:12px;border-radius:99px;background:rgba(255,255,255,.06);overflow:hidden}
.ffill{height:100%;width:0;border-radius:99px;background:linear-gradient(90deg,var(--acc),var(--acc2));box-shadow:0 0 18px rgba(96,165,250,.6);transition:width 1.4s cubic-bezier(.2,.8,.2,1) calc(var(--i)*.18s)}
.funnel.in .ffill{width:var(--w)}.fnum{text-align:right;font-variant-numeric:tabular-nums}
.grid2{display:grid;grid-template-columns:1.3fr 1fr;gap:16px}@media(max-width:860px){.grid2{grid-template-columns:1fr}}
.feed{display:grid;gap:8px}
.feed .item{display:grid;grid-template-columns:1fr auto;gap:4px 12px;padding:12px 14px;background:var(--panel);border:1px solid var(--line);border-radius:12px;transition:.25s;opacity:0;transform:translateX(-14px);animation:slidein .6s cubic-bezier(.2,.8,.2,1) forwards;animation-delay:calc(var(--i)*.06s)}
.feed .item:hover{background:var(--panel2);transform:translateX(4px);border-color:rgba(96,165,250,.35)}
@keyframes slidein{to{opacity:1;transform:none}}
.feed .meta{grid-column:1/-1;display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.score{padding:2px 10px;border-radius:99px;font-size:12px;font-weight:600;border:1px solid var(--line);align-self:start;font-variant-numeric:tabular-nums}
.score.hi{color:var(--ok);border-color:rgba(52,211,153,.5);background:rgba(52,211,153,.1)}.score.mid{color:var(--warn);border-color:rgba(251,191,36,.4);background:rgba(251,191,36,.08)}
.rules{display:grid;gap:8px}.rule{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border-radius:12px;background:var(--panel);border:1px solid var(--line);font-size:13px;opacity:0;animation:slidein .5s forwards;animation-delay:calc(var(--i)*.07s)}
.rule .tick{flex:none;width:20px;height:20px;border-radius:50%;display:grid;place-items:center;font-size:12px;background:rgba(52,211,153,.15);color:var(--ok);box-shadow:0 0 0 0 rgba(52,211,153,.5);animation:pulse 2.6s infinite}
.rule.bad .tick{background:rgba(251,113,133,.15);color:var(--bad)}
.banner{margin-top:14px;padding:12px 16px;border-radius:12px;background:rgba(251,191,36,.1);border:1px solid rgba(251,191,36,.45);color:var(--warn);font-weight:600}
@media(max-width:640px){.frow{grid-template-columns:100px 1fr 44px}}

.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;position:relative}
.step{position:relative;display:flex;flex-direction:column;gap:8px;padding:18px;border-radius:16px;background:var(--panel);border:1px solid var(--line);transition:.3s;opacity:0;transform:translateY(20px)}
.steps.in .step{animation:up .7s cubic-bezier(.2,.8,.2,1) forwards;animation-delay:calc(var(--i)*.15s)}
.step:hover{transform:translateY(-6px);border-color:rgba(167,139,250,.5);box-shadow:0 18px 44px -16px rgba(167,139,250,.5)}
.step .sn{font-size:28px;font-weight:700;background:linear-gradient(135deg,var(--acc),var(--acc2));-webkit-background-clip:text;background-clip:text;color:transparent}
.step b{font-size:15px}
.hero h1{background-size:200% auto;animation:shine 7s linear infinite}
@keyframes shine{to{background-position:200% center}}
@media (prefers-reduced-motion:reduce){*,*:before,*:after{animation:none!important;transition:none!important}.rv{opacity:1;transform:none}.curve .draw{stroke-dashoffset:0}.curve .fade{opacity:1}.ffill{transition:none}.funnel .ffill{width:var(--w)}.feed .item,.rule,.step{opacity:1;transform:none}}
@media (max-width:640px){main{padding:0 14px 50px}th,td{padding:8px 10px}nav.top a{padding:6px 9px}.brand span.t{display:none}}
`;

export function Page({ title, sub, children, active }: { title: string; sub?: string; children: React.ReactNode; active?: string }) {
  const links: [string, string][] = [["/", "Home"], ["/karthik", "Karthik"], ["/summary", "Summary"], ["/demo", "Preview"]];
  return (
    <main>
      <style dangerouslySetInnerHTML={{ __html: css }} />
      <nav className="top">
        <div className="brand"><div className="mark">⚓</div><span className="t">Anchorline Capital</span></div>
        {links.map(([h, l]) => <a key={h} href={h} className={active === h ? "on" : ""}>{l}</a>)}
      </nav>
      <div className="hero">
        <h1>{title}</h1>
        <div className="sub">{sub} Paper account only. Times shown in IST and ET.</div>
        <Refresher />
      </div>
      <Reveal>{children}</Reveal>
    </main>
  );
}

export const Section = ({ children }: { children: React.ReactNode }) => <h2 className="rv">{children}</h2>;

export const Card = ({ label, value, cls }: { label: string; value: string; cls?: string }) => (
  <div className="card"><span className="mut">{label}</span><b className={cls} style={value.length > 16 ? { fontSize: 16 } : undefined}><CountUp text={value} /></b></div>
);

export function Table({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) {
  return (
    <div className="tablewrap rv">
      <table>
        <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>{rows.length ? rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>) : <tr><td colSpan={head.length} className="mut">Nothing yet.</td></tr>}</tbody>
      </table>
    </div>
  );
}

export function Curve({ pts }: { pts: { at: Date; equity: number; spy: number | null }[] }) {
  if (pts.length < 2) return <div className="curve mut rv" style={{ padding: 22 }}>The equity curve appears after the first market-hours snapshots.</div>;
  const W = 1000, H = 260, pad = 34;
  const e0 = pts[0].equity, s0 = pts.find((p) => p.spy)?.spy || null;
  const ei = pts.map((p) => (p.equity / e0) * 100);
  const si = pts.map((p) => (p.spy && s0 ? (p.spy / s0) * 100 : null));
  const all = [...ei, ...(si.filter((x) => x != null) as number[])];
  const lo = Math.min(...all) - 0.2, hi = Math.max(...all) + 0.2;
  const x = (i: number) => pad + (i / (pts.length - 1)) * (W - 2 * pad);
  const y = (v: number) => H - pad - ((v - lo) / (hi - lo)) * (H - 2 * pad);
  const line = (arr: (number | null)[]) => arr.map((v, i) => (v == null ? "" : `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`)).join(" ");
  const area = `${line(ei)} L${x(ei.length - 1).toFixed(1)},${H - pad} L${x(0).toFixed(1)},${H - pad} Z`;
  const ticks = [0, 1, 2, 3].map((k) => lo + ((hi - lo) * k) / 3);
  const last = ei[ei.length - 1];
  return (
    <div className="curve rv">
      <div className="legend">
        <span><i style={{ background: "#60a5fa" }} />Portfolio (indexed to 100)</span>
        <span><i style={{ background: "#fbbf24" }} />SPY (indexed to 100)</span>
        <span style={{ marginLeft: "auto" }}>{both(pts[0].at)} to {both(pts[pts.length - 1].at)}</span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", display: "block" }}>
        <defs><linearGradient id="ag" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#60a5fa" stopOpacity=".35" /><stop offset="1" stopColor="#60a5fa" stopOpacity="0" /></linearGradient></defs>
        {ticks.map((t, k) => (<g key={k}><line x1={pad} x2={W - pad} y1={y(t)} y2={y(t)} stroke="rgba(255,255,255,.07)" /><text x={4} y={y(t) + 4} fontSize="10" fill="#8a97ab">{t.toFixed(1)}</text></g>))}
        <path className="fade" d={area} fill="url(#ag)" />
        <path className="draw" style={{ ["--len" as any]: 4000 }} pathLength={4000} d={line(si)} stroke="#fbbf24" fill="none" strokeWidth="1.6" strokeDasharray="6 5" strokeLinecap="round" opacity=".85" />
        <path className="draw" style={{ ["--len" as any]: 4000 }} pathLength={4000} d={line(ei)} stroke="#60a5fa" fill="none" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
        <circle className="fade" cx={x(ei.length - 1)} cy={y(last)} r="5" fill="#60a5fa" />
        <circle className="fade" cx={x(ei.length - 1)} cy={y(last)} r="5" fill="none" stroke="#60a5fa"><animate attributeName="r" values="5;16" dur="1.8s" repeatCount="indefinite" /><animate attributeName="opacity" values=".8;0" dur="1.8s" repeatCount="indefinite" /></circle>
      </svg>
    </div>
  );
}
function both(d: Date) {
  return new Date(d).toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
}
