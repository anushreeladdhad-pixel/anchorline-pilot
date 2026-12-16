"use client";
import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

/** Re-fetches server data every 60 s without a full page flash. */
export function Refresher() {
  const router = useRouter();
  const [left, setLeft] = useState(60);
  useEffect(() => {
    const t = setInterval(() => {
      setLeft((l) => {
        if (l <= 1) { router.refresh(); return 60; }
        return l - 1;
      });
    }, 1000);
    return () => clearInterval(t);
  }, [router]);
  return (
    <span className="live" title="Data refreshes every 60 seconds">
      <i className="pulse" /> Live · refresh in {left}s
    </span>
  );
}

/** Animates the first number found in the text (keeps $ , % and sign as they are). */
export function CountUp({ text }: { text: string }) {
  const m = text.match(/-?\d[\d,]*\.?\d*/);
  const [shown, setShown] = useState(m ? text.replace(m[0], zero(m[0])) : text);
  const done = useRef(false);
  useEffect(() => {
    if (!m || done.current) { setShown(text); return; }
    done.current = true;
    const raw = m[0];
    const target = parseFloat(raw.replace(/,/g, ""));
    const dec = raw.includes(".") ? raw.split(".")[1].length : 0;
    const comma = raw.includes(",");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce || !isFinite(target)) { setShown(text); return; }
    const t0 = performance.now(), dur = 1100;
    let id = 0;
    const tick = (now: number) => {
      const p = Math.min(1, (now - t0) / dur);
      const e = 1 - Math.pow(1 - p, 3);
      const v = target * e;
      let s = v.toFixed(dec);
      if (comma) { const [a, b] = s.split("."); s = Number(a).toLocaleString("en-US") + (b ? "." + b : ""); }
      setShown(text.replace(raw, s));
      if (p < 1) id = requestAnimationFrame(tick); else setShown(text);
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);
  return <>{shown}</>;
}
function zero(raw: string) {
  const dec = raw.includes(".") ? raw.split(".")[1].length : 0;
  return (0).toFixed(dec);
}

/** Adds .in to elements as they scroll into view. */
export function Reveal({ children }: { children: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { threshold: 0.08 });
    el.querySelectorAll(".rv").forEach((n) => io.observe(n));
    return () => io.disconnect();
  }, []);
  return <div ref={ref}>{children}</div>;
}

/** US market clock: open/closed status with a live countdown. */
export function MarketClock() {
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => { setNow(new Date()); const t = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(t); }, []);
  if (!now) return <div className="clock rv"><span className="mut">Market clock</span><b>–</b></div>;
  const et = new Date(now.toLocaleString("en-US", { timeZone: "America/New_York" }));
  const mins = et.getHours() * 60 + et.getMinutes();
  const day = et.getDay();
  const weekday = day >= 1 && day <= 5;
  const open = 9 * 60 + 30, close = 16 * 60;
  const isOpen = weekday && mins >= open && mins < close;
  let target = new Date(et);
  let label = "";
  if (isOpen) { target.setHours(16, 0, 0, 0); label = "closes in"; }
  else {
    target.setHours(9, 30, 0, 0);
    if (!(weekday && mins < open)) { do { target.setDate(target.getDate() + 1); } while ([0, 6].includes(target.getDay())); }
    label = "opens in";
  }
  const ms = Math.max(0, target.getTime() - et.getTime());
  const h = Math.floor(ms / 3600000), m = Math.floor((ms % 3600000) / 60000), s = Math.floor((ms % 60000) / 1000);
  const p = (n: number) => String(n).padStart(2, "0");
  const ist = now.toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata", hour12: false });
  return (
    <div className={"clock rv " + (isOpen ? "open" : "shut")}>
      <span className="mut">US market · {isOpen ? "OPEN" : "CLOSED"}</span>
      <b><i className="pulse" style={isOpen ? undefined : { background: "var(--warn)", animationName: "none" }} /> {label} {h > 99 ? Math.floor(h / 24) + "d " + (h % 24) + "h" : `${p(h)}:${p(m)}:${p(s)}`}</b>
      <span className="mut">{ist} IST · {p(et.getHours())}:{p(et.getMinutes())} ET</span>
    </div>
  );
}

/** Scrolling headline ticker. */
export function Ticker({ items }: { items: string[] }) {
  if (!items.length) return null;
  const row = [...items, ...items];
  return (
    <div className="ticker"><div className="track">{row.map((t, i) => <span key={i}>◆ {t}</span>)}</div></div>
  );
}

/** Funnel bars that grow when scrolled into view. */
export function Funnel({ steps }: { steps: { label: string; n: number }[] }) {
  const max = Math.max(1, ...steps.map((s) => s.n));
  return (
    <div className="funnel rv">
      {steps.map((s, i) => (
        <div className="frow" key={s.label} style={{ ["--i" as any]: i }}>
          <span className="flabel">{s.label}</span>
          <div className="fbar"><div className="ffill" style={{ ["--w" as any]: Math.max(2, (s.n / max) * 100) + "%" }} /></div>
          <b className="fnum"><CountUp text={String(s.n)} /></b>
        </div>
      ))}
    </div>
  );
}
