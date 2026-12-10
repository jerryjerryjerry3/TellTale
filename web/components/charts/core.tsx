"use client";
/**
 * Tiny chart toolkit shared by every chart.
 *
 * We draw charts as plain SVG instead of using a chart library. It is more
 * code, but every pixel is visible and adjustable, and the whole site stays
 * small. The core idea is a *scale*: a function mapping a data value
 * (e.g. a share of 0.30) to a pixel position (e.g. y = 42).
 *
 * Every chart uses a fixed internal coordinate system (the SVG viewBox) and
 * then stretches to its container's width with CSS, so it is responsive
 * without any resize code.
 */
import { useState, type ReactNode } from "react";

export type Scale = ((v: number) => number) & { domain: [number, number]; range: [number, number] };

/** Linear scale: maps [d0, d1] onto [r0, r1]. */
export function linear(domain: [number, number], range: [number, number]): Scale {
  const [d0, d1] = domain;
  const [r0, r1] = range;
  const f = ((v: number) => r0 + ((v - d0) / (d1 - d0 || 1)) * (r1 - r0)) as Scale;
  f.domain = domain;
  f.range = range;
  return f;
}

/** Log scale (base 10) for data spanning orders of magnitude. */
export function log10(domain: [number, number], range: [number, number]): Scale {
  const inner = linear([Math.log10(domain[0]), Math.log10(domain[1])], range);
  const f = ((v: number) => inner(Math.log10(Math.max(v, domain[0])))) as Scale;
  f.domain = domain;
  f.range = range;
  return f;
}

/** "Nice" tick values (1, 2, 5 x 10^k steps) covering [lo, hi]. */
export function ticks(lo: number, hi: number, count = 5): number[] {
  if (!(hi > lo)) return [lo];
  const raw = (hi - lo) / count;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toPrecision(12));
  return out;
}

/** Powers of ten between lo and hi, for log axes. */
export function logTicks(lo: number, hi: number): number[] {
  const out: number[] = [];
  for (let e = Math.ceil(Math.log10(lo)); e <= Math.floor(Math.log10(hi)); e++) out.push(Math.pow(10, e));
  return out;
}

export interface Margins {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

/** Horizontal grid lines + y-axis labels. */
export function YAxis({ scale, values, width, left, format, title }: {
  scale: Scale; values: number[]; width: number; left: number; format: (v: number) => string; title?: string;
}) {
  return (
    <g>
      {values.map((v) => (
        <g key={v}>
          <line x1={left} x2={width} y1={scale(v)} y2={scale(v)} stroke="var(--c-grid)" />
          <text x={left - 6} y={scale(v)} dy="0.32em" textAnchor="end">{format(v)}</text>
        </g>
      ))}
      {title && (
        <text className="axis-title" transform={`translate(12 ${(scale.range[0] + scale.range[1]) / 2}) rotate(-90)`} textAnchor="middle">
          {title}
        </text>
      )}
    </g>
  );
}

/** X-axis labels at given positions + optional title under them. */
export function XAxis({ items, y, title, width, left }: {
  items: { x: number; label: string }[]; y: number; title?: string; width: number; left: number;
}) {
  return (
    <g>
      <line x1={left} x2={width} y1={y} y2={y} stroke="var(--line)" />
      {items.map((t, i) => (
        <text key={i} x={t.x} y={y + 14} textAnchor="middle">{t.label}</text>
      ))}
      {title && (
        <text className="axis-title" x={(left + width) / 2} y={y + 32} textAnchor="middle">{title}</text>
      )}
    </g>
  );
}

/**
 * Hover tooltips. Charts call `show(event, content)` on mouse move and
 * `hide()` on leave; the tooltip box follows the pointer inside the chart's
 * wrapper (which is `position: relative`).
 */
export function useTooltip() {
  const [tip, setTip] = useState<{ x: number; y: number; content: ReactNode } | null>(null);
  function show(e: React.MouseEvent, content: ReactNode) {
    const box = (e.currentTarget as Element).closest("[data-chart]")!.getBoundingClientRect();
    setTip({ x: e.clientX - box.left, y: e.clientY - box.top, content });
  }
  const hide = () => setTip(null);
  const node = tip ? (
    <div
      role="tooltip"
      className="pointer-events-none absolute z-20 max-w-[16rem] rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs shadow-lg"
      style={{ left: tip.x + 12, top: tip.y + 12, transform: tip.x > 360 ? "translateX(calc(-100% - 24px))" : undefined }}
    >
      {tip.content}
    </div>
  ) : null;
  return { show, hide, node };
}

/** Wrapper: positions the tooltip and adds the caption under every chart. */
export function ChartFrame({ children, caption, tooltip, legend }: {
  children: ReactNode; caption?: string; tooltip?: ReactNode; legend?: ReactNode;
}) {
  return (
    <figure className="w-full">
      {legend && <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">{legend}</div>}
      <div data-chart className="relative">
        {children}
        {tooltip}
      </div>
      {caption && <figcaption className="mt-2 text-[13px] leading-relaxed text-muted">{caption}</figcaption>}
    </figure>
  );
}

export function LegendSwatch({ color, label, line = false }: { color: string; label: string; line?: boolean }) {
  return (
    <span className="flex items-center gap-1.5">
      <i className={line ? "inline-block h-0.5 w-3.5" : "inline-block h-2.5 w-2.5 rounded-sm"} style={{ background: color }} />
      {label}
    </span>
  );
}
