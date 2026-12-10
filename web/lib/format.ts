/** Small formatting helpers shared by pages and charts. */
import type { Level } from "./types";

export const LEVEL_TEXT: Record<Level, string> = {
  consistent: "Consistent",
  worth_a_look: "Worth a look",
  strongly_unusual: "Strongly unusual",
};

export const num = (x: number, digits = 0) =>
  x.toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits });

export const pct = (x: number | null | undefined, digits = 0) =>
  x == null ? "–" : `${(100 * x).toFixed(digits)}%`;

/** p-values: show tiny ones as "< 0.0001" rather than 0. */
export function pval(p: number | null | undefined): string {
  if (p == null) return "–";
  if (p < 0.0001) return "< 0.0001";
  if (p < 0.001) return p.toFixed(4);
  return p.toFixed(3);
}

/** "If this data were natural, a result this extreme would happen about X% of the time." */
export function pSentence(p: number, reps: number): string {
  if (p <= 1 / reps + 1e-12 || p < 1e-4) {
    return `In ${num(reps)} simulations of natural data, none was this extreme (p < ${pval(1 / reps)}).`;
  }
  const share = 100 * p;
  const s = share < 1 ? share.toFixed(1) : share.toFixed(0);
  return `If this data were natural, a result this extreme would happen about ${s}% of the time (p = ${pval(p)}).`;
}

/** Compact numbers for axes: 1,200 -> 1.2k, 3,400,000 -> 3.4M. */
export function compact(x: number): string {
  const a = Math.abs(x);
  if (a >= 1e9) return `${(x / 1e9).toFixed(1)}B`;
  if (a >= 1e6) return `${(x / 1e6).toFixed(1)}M`;
  if (a >= 1e4) return `${(x / 1e3).toFixed(0)}k`;
  if (a >= 1e3) return `${(x / 1e3).toFixed(1)}k`;
  if (a >= 1) return x.toFixed(a < 10 ? 1 : 0);
  if (a === 0) return "0";
  return x.toPrecision(2);
}

/** Display a feature value according to its unit. */
export function featureValue(v: number, unit: string): string {
  if (unit === "%") return pct(v, v < 0.1 ? 1 : 0);
  if (unit === "x") return `${v.toFixed(1)}x`;
  if (unit === "$") return `$${num(v)}`;
  return Math.abs(v) >= 100 ? num(v) : v.toFixed(2);
}
