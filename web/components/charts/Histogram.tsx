"use client";
/**
 * Histogram with an optional log-scale toggle and an optional vertical
 * marker (used for the anomaly-score threshold).
 */
import { useState } from "react";
import { compact } from "@/lib/format";
import type { HistogramData } from "@/lib/types";
import { ChartFrame, XAxis, YAxis, linear, log10, logTicks, ticks, useTooltip } from "./core";

interface Props {
  linearData: HistogramData;
  logData?: HistogramData;
  xTitle: string;
  caption?: string;
  marker?: { value: number; label: string };
  highlightAbove?: boolean; // shade bars right of the marker
  height?: number;
}

export default function Histogram({ linearData, logData, xTitle, caption, marker, highlightAbove, height = 200 }: Props) {
  const [useLog, setUseLog] = useState(false);
  const data = useLog && logData ? logData : linearData;
  const W = 560, H = height, m = { top: 22, right: 12, bottom: 42, left: 46 };
  const lo = data.edges[0], hi = data.edges[data.edges.length - 1];
  const x = useLog && logData ? log10([lo, hi], [m.left, W - m.right]) : linear([lo, hi], [m.left, W - m.right]);
  const top = Math.max(...data.counts) * 1.1 || 1;
  const y = linear([0, top], [H - m.bottom, m.top]);
  const tt = useTooltip();
  const xt = useLog && logData ? logTicks(lo, hi) : ticks(lo, hi, 5);
  const fmt = (v: number) => (Math.abs(v) < 1 && v !== 0 ? v.toFixed(2) : compact(v));

  return (
    <ChartFrame
      caption={caption}
      tooltip={tt.node}
      legend={
        logData ? (
          <div className="ml-auto inline-flex overflow-hidden rounded-md border border-line text-xs">
            {[false, true].map((l) => (
              <button key={String(l)} onClick={() => setUseLog(l)} className={`px-2 py-0.5 ${useLog === l ? "bg-ink text-bg" : "text-muted hover:text-ink"}`}>
                {l ? "log scale" : "linear"}
              </button>
            ))}
          </div>
        ) : undefined
      }
    >
      <svg viewBox={`0 0 ${W} ${H}`} className="chart w-full" role="img" aria-label={`Histogram of ${xTitle}`}>
        <YAxis scale={y} values={ticks(0, top, 3)} width={W - m.right} left={m.left} format={compact} title="count" />
        {data.counts.map((c, i) => {
          const x0 = x(data.edges[i]), x1 = x(data.edges[i + 1]);
          const hot = highlightAbove && marker && data.edges[i] >= marker.value;
          return (
            <rect
              key={i}
              x={x0 + 0.5}
              y={y(c)}
              width={Math.max(x1 - x0 - 1, 0.5)}
              height={y(0) - y(c)}
              fill={hot ? "var(--c-tail)" : "var(--c-observed)"}
              opacity={hot ? 0.85 : 0.9}
              onMouseMove={(e) => tt.show(e, <><div>{fmt(data.edges[i])} – {fmt(data.edges[i + 1])}</div><div className="font-semibold">{c.toLocaleString()}</div></>)}
              onMouseLeave={tt.hide}
            />
          );
        })}
        {marker && (
          <g>
            <line x1={x(marker.value)} x2={x(marker.value)} y1={m.top - 4} y2={H - m.bottom} stroke="var(--ink)" strokeWidth={1.5} strokeDasharray="4 3" />
            <text x={x(marker.value) + 5} y={m.top + 4} style={{ fill: "var(--ink)" }}>{marker.label}</text>
          </g>
        )}
        <XAxis items={xt.map((t) => ({ x: x(t), label: fmt(t) }))} y={H - m.bottom} title={xTitle + (useLog ? " (log scale)" : "")} width={W - m.right} left={m.left} />
      </svg>
    </ChartFrame>
  );
}
