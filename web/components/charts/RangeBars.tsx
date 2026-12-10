"use client";
/**
 * One row per feature: the grey band is the typical range (5th to 95th
 * percentile of all items), the tick is the median, the dot is this item.
 * Each row gets its own scale, so features with different units can share
 * one chart. A red dot means the item is outside the typical range in the
 * suspicious direction.
 */
import { featureValue } from "@/lib/format";
import type { FeatureValue } from "@/lib/types";
import { ChartFrame, useTooltip } from "./core";

export default function RangeBars({ features, caption }: { features: FeatureValue[]; caption?: string }) {
  const W = 560, rowH = 26, left = 150, right = 70;
  const H = features.length * rowH + 8;
  const tt = useTooltip();

  return (
    <ChartFrame
      caption={caption}
      tooltip={tt.node}
      legend={
        <>
          <span className="flex items-center gap-1.5"><i className="inline-block h-2 w-5 rounded-sm bg-[var(--c-null)]" />typical range (5th–95th pct)</span>
          <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-0.5 bg-ink" />median</span>
          <span className="flex items-center gap-1.5"><i className="inline-block h-2.5 w-2.5 rounded-full bg-[var(--c-tail)]" />this item (unusual)</span>
        </>
      }
    >
      <svg viewBox={`0 0 ${W} ${H}`} className="chart w-full" role="img" aria-label="This item's feature values compared with the typical range">
        {features.map((f, i) => {
          const lo = Math.min(f.low, f.value, f.typical);
          const hi = Math.max(f.high, f.value, f.typical);
          const pad = (hi - lo) * 0.08 || 1;
          const sx = (v: number) => left + ((v - (lo - pad)) / (hi + pad - (lo - pad))) * (W - left - right);
          const yy = 4 + i * rowH + rowH / 2;
          const unusual = f.z >= 2;
          return (
            <g
              key={f.name}
              onMouseMove={(e) =>
                tt.show(e, (
                  <>
                    <div className="font-semibold">{f.label}</div>
                    <div>This item: {featureValue(f.value, f.unit)}</div>
                    <div>Typical: {featureValue(f.typical, f.unit)} (range {featureValue(f.low, f.unit)}–{featureValue(f.high, f.unit)})</div>
                    <div className="text-muted">robust z = {f.z.toFixed(1)}</div>
                  </>
                ))
              }
              onMouseLeave={tt.hide}
            >
              <rect x={0} y={yy - rowH / 2} width={W} height={rowH} fill={i % 2 ? "transparent" : "var(--c-grid)"} opacity={0.35} />
              <text x={left - 10} y={yy} dy="0.32em" textAnchor="end" style={{ fill: "var(--ink)", fontFamily: "var(--font-sans)" }}>{f.label}</text>
              <line x1={left} x2={W - right} y1={yy} y2={yy} stroke="var(--line)" />
              <rect x={sx(f.low)} y={yy - 4} width={Math.max(sx(f.high) - sx(f.low), 2)} height={8} rx={4} fill="var(--c-null)" />
              <line x1={sx(f.typical)} x2={sx(f.typical)} y1={yy - 7} y2={yy + 7} stroke="var(--ink)" strokeWidth={1.5} />
              <circle cx={sx(f.value)} cy={yy} r={5} fill={unusual ? "var(--c-tail)" : "var(--c-observed)"} stroke="var(--surface)" strokeWidth={1.5} />
              <text x={W - right + 8} y={yy} dy="0.32em" style={{ fill: unusual ? "var(--c-tail)" : "var(--muted)", fontWeight: unusual ? 600 : 400 }}>
                {featureValue(f.value, f.unit)}
              </text>
            </g>
          );
        })}
      </svg>
    </ChartFrame>
  );
}
