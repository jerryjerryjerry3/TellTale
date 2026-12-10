"use client";
/**
 * Hero animation: amounts scroll past on a "tape", their first digit is
 * pulled out, and the Benford chart on the right fills up live. Every few
 * seconds the tape switches to invented amounts (first digit uniform), and
 * the scanner shows the gap growing, then switches back.
 *
 * How the animation works: a timer (setInterval) adds one number every
 * 110 ms to React state; React re-renders and CSS transitions animate the
 * bar heights. With "reduce motion" turned on, we show a finished chart.
 */
import { useEffect, useRef, useState } from "react";

const BENFORD = [1, 2, 3, 4, 5, 6, 7, 8, 9].map((d) => Math.log10(1 + 1 / d));
const WINDOW = 400; // the chart shows the last 400 numbers

/** A "natural" amount: log-uniform over 4 orders of magnitude gives Benford digits. */
function natural() {
  return Math.pow(10, 1 + Math.random() * 4);
}
/** An "invented" amount: every first digit equally likely. */
function invented() {
  const d = 1 + Math.floor(Math.random() * 9);
  return (d + Math.random()) * Math.pow(10, 1 + Math.floor(Math.random() * 3));
}
const firstDigit = (x: number) => Number(String(Math.floor(x))[0]);

export default function HeroScanner() {
  const [tape, setTape] = useState<{ v: number; fake: boolean; id: number }[]>([]);
  const [digits, setDigits] = useState<number[]>([]);
  const [fakeMode, setFakeMode] = useState(false);
  const idRef = useRef(0);
  const tick = useRef(0);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      // Static version: one finished batch of natural numbers.
      setDigits(Array.from({ length: WINDOW }, () => firstDigit(natural())));
      return;
    }
    const timer = setInterval(() => {
      tick.current += 1;
      // 9 s natural, 5 s invented, repeat.
      const fake = tick.current % 127 > 82;
      setFakeMode(fake);
      const v = fake ? invented() : natural();
      idRef.current += 1;
      setTape((t) => [{ v, fake, id: idRef.current }, ...t].slice(0, 7));
      setDigits((ds) => [...ds, firstDigit(v)].slice(-WINDOW));
    }, 110);
    return () => clearInterval(timer);
  }, []);

  const n = Math.max(digits.length, 1);
  const shares = [1, 2, 3, 4, 5, 6, 7, 8, 9].map((d) => digits.filter((x) => x === d).length / n);
  const tvd = 0.5 * shares.reduce((s, x, i) => s + Math.abs(x - BENFORD[i]), 0);
  const H = 150;
  const max = 0.34;

  return (
    <div className="relative overflow-hidden rounded-2xl border border-line bg-surface p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <span className="eyebrow">live scan · first digits</span>
        <span className={`font-mono text-xs ${tvd > 0.09 ? "text-bad" : "text-ok"}`}>TVD {tvd.toFixed(3)}</span>
      </div>
      <div className="mt-4 grid grid-cols-[6.25rem_1fr] gap-3 sm:grid-cols-[7.5rem_1fr] sm:gap-5">
        {/* The tape of incoming amounts */}
        <ul className="h-[170px] space-y-1.5 overflow-hidden font-mono text-[11.5px] sm:text-[13px]" aria-hidden>
          {tape.map((t, i) => {
            const s = t.v.toLocaleString("en-US", { maximumFractionDigits: 2, minimumFractionDigits: 2 });
            return (
              <li key={t.id} className="tabular flex justify-end" style={{ opacity: 1 - i * 0.13 }}>
                <span className={`rounded px-1 ${t.fake ? "bg-bad-bg text-bad" : "bg-surface-2 text-ink"}`}>{s[0]}</span>
                <span className="text-muted">{s.slice(1)}</span>
              </li>
            );
          })}
        </ul>
        {/* The live Benford chart */}
        <svg viewBox={`0 0 270 ${H + 22}`} className="chart w-full" role="img" aria-label="First-digit shares compared with Benford's Law">
          {shares.map((s, i) => {
            // Round to 0.01px so the server and browser print identical numbers.
            const h = Math.round((s / max) * H * 100) / 100;
            const eh = Math.round((BENFORD[i] / max) * H * 100) / 100;
            const x = i * 30 + 4;
            return (
              <g key={i}>
                <rect x={x} y={H - h} width={22} height={h} rx={2} fill="var(--c-observed)" style={{ transition: "all 120ms linear" }} />
                <line x1={x - 2} x2={x + 24} y1={H - eh} y2={H - eh} stroke="var(--c-expected)" strokeWidth={2.5} />
                <text x={x + 11} y={H + 16} textAnchor="middle">{i + 1}</text>
              </g>
            );
          })}
        </svg>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
        <span className="flex items-center gap-1.5"><i className="inline-block h-2.5 w-2.5 rounded-sm bg-[var(--c-observed)]" />observed share</span>
        <span className="flex items-center gap-1.5"><i className="inline-block h-0.5 w-3 bg-[var(--c-expected)]" />Benford expects</span>
        <span className={`ml-auto font-medium ${fakeMode ? "text-bad" : "text-ok"}`}>
          {fakeMode ? "invented amounts arriving: gap widening" : "natural amounts: close fit"}
        </span>
      </div>
    </div>
  );
}
