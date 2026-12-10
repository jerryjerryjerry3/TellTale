"use client";
/**
 * Smaller charts used by specific checks: horizontal bars (top repeated
 * values, approval-limit bands), a scatter plot (new-vendor ramp-up) and a
 * weekday x hour heatmap (timing clusters).
 */
import { compact, num } from "@/lib/format";
import { ChartFrame, LegendSwatch, XAxis, YAxis, linear, log10, logTicks, ticks, useTooltip } from "./core";

/** Horizontal bars, e.g. "the 10 most common amounts". */
export function HBars({ items, valueLabel, caption, highlight }: {
  items: { label: string; value: number; note?: string }[]; valueLabel: string; caption?: string; highlight?: (i: number) => boolean;
}) {
  const W = 560, rowH = 22, left = 120, right = 60;
  const H = items.length * rowH + 6;
  const max = Math.max(...items.map((d) => d.value)) || 1;
  const x = linear([0, max], [left, W - right]);
  const tt = useTooltip();
  return (
    <ChartFrame caption={caption} tooltip={tt.node}>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart w-full" role="img" aria-label={valueLabel}>
        {items.map((d, i) => {
          const yy = 3 + i * rowH;
          const hot = highlight?.(i);
          return (
            <g key={i} onMouseMove={(e) => tt.show(e, <><div className="font-semibold">{d.label}</div><div>{valueLabel}: {num(d.value)}</div>{d.note && <div className="text-muted">{d.note}</div>}</>)} onMouseLeave={tt.hide}>
              <text x={left - 8} y={yy + rowH / 2} dy="0.32em" textAnchor="end">{d.label}</text>
              <rect x={left} y={yy + 3} width={Math.max(x(d.value) - left, 1)} height={rowH - 6} rx={2} fill={hot ? "var(--c-tail)" : "var(--c-observed)"} />
              <text x={x(d.value) + 6} y={yy + rowH / 2} dy="0.32em">{compact(d.value)}</text>
            </g>
          );
        })}
      </svg>
    </ChartFrame>
  );
}

/** Scatter (log-log): each vendor's first 90 days. Flagged vendors in red. */
export function Scatter({ points, xLabel, yLabel, caption }: {
  points: { group: string; x: number; y: number; new: boolean; flagged: boolean }[]; xLabel: string; yLabel: string; caption?: string;
}) {
  const W = 560, H = 280, m = { top: 12, right: 14, bottom: 44, left: 58 };
  const xs = points.map((p) => Math.max(p.x, 1)), ys = points.map((p) => Math.max(p.y, 1));
  const x = log10([Math.min(...xs) * 0.8, Math.max(...xs) * 1.25], [m.left, W - m.right]);
  const y = log10([Math.min(...ys) * 0.8, Math.max(...ys) * 1.25], [H - m.bottom, m.top]);
  const tt = useTooltip();
  const ordered = [...points].sort((a, b) => Number(a.flagged) - Number(b.flagged)); // flagged drawn on top
  return (
    <ChartFrame
      caption={caption}
      tooltip={tt.node}
      legend={<><LegendSwatch color="var(--c-null)" label="established vendor" /><LegendSwatch color="var(--c-observed)" label="new vendor" /><LegendSwatch color="var(--c-tail)" label="flagged" /></>}
    >
      <svg viewBox={`0 0 ${W} ${H}`} className="chart w-full" role="img" aria-label={`${yLabel} vs ${xLabel}`}>
        <YAxis scale={y} values={logTicks(...y.domain)} width={W - m.right} left={m.left} format={(v) => `$${compact(v)}`} title={yLabel} />
        {ordered.map((p) => (
          <circle
            key={p.group}
            cx={x(Math.max(p.x, 1))}
            cy={y(Math.max(p.y, 1))}
            r={p.flagged ? 6 : 3.5}
            fill={p.flagged ? "var(--c-tail)" : p.new ? "var(--c-observed)" : "var(--c-null)"}
            opacity={p.flagged ? 1 : 0.75}
            stroke={p.flagged ? "var(--surface)" : "none"}
            onMouseMove={(e) => tt.show(e, <><div className="font-semibold">{p.group}</div><div>{p.x} payments, ${num(p.y)}</div><div className="text-muted">{p.new ? "new vendor" : "present from the start"}</div></>)}
            onMouseLeave={tt.hide}
          />
        ))}
        <XAxis items={logTicks(...x.domain).map((t) => ({ x: x(t), label: compact(t) }))} y={H - m.bottom} title={xLabel} width={W - m.right} left={m.left} />
      </svg>
    </ChartFrame>
  );
}

/** Weekday x hour heatmap of when records were created. */
export function Heatmap({ rows, values, caption }: { rows: string[]; values: number[][]; caption?: string }) {
  const W = 600, left = 36, top = 6, cell = (W - left - 6) / 24, H = top + rows.length * cell + 30;
  const max = Math.max(...values.flat()) || 1;
  const tt = useTooltip();
  return (
    <ChartFrame caption={caption} tooltip={tt.node}>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart w-full" role="img" aria-label="Records by weekday and hour">
        {values.map((row, r) =>
          row.map((v, h) => (
            <rect
              key={`${r}-${h}`}
              x={left + h * cell + 1}
              y={top + r * cell + 1}
              width={cell - 2}
              height={cell - 2}
              rx={2}
              fill={v ? "var(--c-observed)" : "var(--c-grid)"}
              opacity={v ? 0.15 + 0.85 * Math.sqrt(v / max) : 1}
              onMouseMove={(e) => tt.show(e, <><div className="font-semibold">{rows[r]} {String(h).padStart(2, "0")}:00</div><div>{num(v)} records</div></>)}
              onMouseLeave={tt.hide}
            />
          )),
        )}
        {rows.map((d, r) => <text key={d} x={left - 6} y={top + r * cell + cell / 2} dy="0.32em" textAnchor="end">{d}</text>)}
        {[0, 6, 12, 18, 23].map((h) => <text key={h} x={left + h * cell + cell / 2} y={H - 14} textAnchor="middle">{h}:00</text>)}
      </svg>
    </ChartFrame>
  );
}

/** Three price bands around an approval limit (below / just under / just over). */
export function LimitBands({ limit, below, under, over, caption }: { limit: number; below: number; under: number; over: number; caption?: string }) {
  const W = 560, H = 200, m = { top: 14, right: 12, bottom: 44, left: 46 };
  const bars = [
    { label: `$${compact(limit * 0.81)}–${compact(limit * 0.9)}`, v: below, hot: false },
    { label: `$${compact(limit * 0.9)}–${compact(limit)} (just under)`, v: under, hot: true },
    { label: `$${compact(limit)}–${compact(limit / 0.9)}`, v: over, hot: false },
  ];
  const top = Math.max(below, under, over) * 1.15 || 1;
  const y = linear([0, top], [H - m.bottom, m.top]);
  const band = (W - m.left - m.right) / 3;
  const expected = (below + under + over) / 3;
  const tt = useTooltip();
  return (
    <ChartFrame caption={caption} tooltip={tt.node} legend={<LegendSwatch color="var(--c-expected)" label="equal split (what smooth data would give)" line />}>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart w-full" role="img" aria-label={`Payments in three bands around the $${num(limit)} limit`}>
        <YAxis scale={y} values={ticks(0, top, 4)} width={W - m.right} left={m.left} format={compact} title="payments" />
        {bars.map((b, i) => (
          <rect key={i} x={m.left + band * i + band * 0.2} y={y(b.v)} width={band * 0.6} height={y(0) - y(b.v)} rx={2} fill={b.hot ? "var(--c-tail)" : "var(--c-observed)"}
            onMouseMove={(e) => tt.show(e, <><div className="font-semibold">{b.label}</div><div>{num(b.v)} payments</div></>)} onMouseLeave={tt.hide} />
        ))}
        <line x1={m.left} x2={W - m.right} y1={y(expected)} y2={y(expected)} stroke="var(--c-expected)" strokeWidth={2} strokeDasharray="5 4" />
        <XAxis items={bars.map((b, i) => ({ x: m.left + band * (i + 0.5), label: b.label }))} y={H - m.bottom} title={`price band around the $${num(limit)} limit`} width={W - m.right} left={m.left} />
      </svg>
    </ChartFrame>
  );
}
