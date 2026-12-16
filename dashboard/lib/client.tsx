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
