"use client";
/**
 * Over-time chart: bars = records per period (right axis is implied by the
 * tooltip), line = a metric per period (e.g. how far that month's digits are
 * from expected), dashed vertical lines = detected change points.
 */
import { compact } from "@/lib/format";
import { ChartFrame, LegendSwatch, XAxis, YAxis, linear, ticks, useTooltip } from "./core";

interface Props {
  periods: string[];
  counts: number[];
  metric?: number[] | null;
  metricLabel?: string;
  metricFormat?: (v: number) => string;
  changes?: { period: string; label: string; strong: boolean }[];
  caption?: string;
  height?: number;
}

export default function TimelineChart({ periods, counts, metric, metricLabel, metricFormat = (v) => v.toFixed(3), changes = [], caption, height = 240 }: Props) {
  const W = 640, H = height, m = { top: 26, right: 14, bottom: 42, left: 50 };
  const band = (W - m.left - m.right) / periods.length;
  const cx = (i: number) => m.left + band * (i + 0.5);
  const showMetric = metric && metric.length === periods.length;
  // With a metric, the bars become a faint backdrop scaled to the lower half.
  const yCount = linear([0, Math.max(...counts) * (showMetric ? 2.2 : 1.1) || 1], [H - m.bottom, m.top]);
  const mTop = showMetric ? Math.max(...metric!) * 1.15 || 1 : 1;
  const yMetric = linear([0, mTop], [H - m.bottom, m.top]);
  const tt = useTooltip();
  const every = Math.ceil(periods.length / 7); // ~7 labels fit without overlapping

  return (
    <ChartFrame
      caption={caption}
      tooltip={tt.node}
      legend={
        <>
          <LegendSwatch color="var(--c-null)" label="records per period" />
          {showMetric && <LegendSwatch color="var(--c-observed)" label={metricLabel ?? "metric"} line />}
          {changes.length > 0 && <LegendSwatch color="var(--c-tail)" label="most likely change point" line />}
        </>
      }
    >
      <svg viewBox={`0 0 ${W} ${H}`} className="chart w-full" role="img" aria-label="Records and metric over time">
        {showMetric ? (
          <YAxis scale={yMetric} values={ticks(0, mTop, 4)} width={W - m.right} left={m.left} format={metricFormat} title={metricLabel} />
        ) : (
          <YAxis scale={yCount} values={ticks(0, yCount.domain[1], 4)} width={W - m.right} left={m.left} format={compact} title="records" />
        )}
        {counts.map((c, i) => (
          <rect key={i} x={cx(i) - band * 0.4} y={yCount(c)} width={band * 0.8} height={yCount(0) - yCount(c)} fill="var(--c-null)" opacity={showMetric ? 0.55 : 1} />
        ))}
        {showMetric && (
          <>
            <polyline points={metric!.map((v, i) => `${cx(i)},${yMetric(v)}`).join(" ")} fill="none" stroke="var(--c-observed)" strokeWidth={2.2} />
            {metric!.map((v, i) => <circle key={i} cx={cx(i)} cy={yMetric(v)} r={2.6} fill="var(--c-observed)" />)}
          </>
        )}
        {changes.map((c) => {
          const i = periods.indexOf(c.period);
          if (i < 0) return null;
          const xx = cx(i) - band / 2;
          return (
            <g key={c.period + c.label}>
              <line x1={xx} x2={xx} y1={m.top - 8} y2={H - m.bottom} stroke="var(--c-tail)" strokeWidth={2} strokeDasharray={c.strong ? undefined : "5 4"} />
              <text x={xx + 4} y={m.top - 12} style={{ fill: "var(--c-tail)", fontWeight: 600 }}>{c.label}</text>
            </g>
          );
        })}
        {/* invisible hover targets, one per period */}
        {periods.map((p, i) => (
          <rect
            key={p}
            x={cx(i) - band / 2}
            y={m.top}
            width={band}
            height={H - m.top - m.bottom}
            fill="transparent"
            onMouseMove={(e) =>
              tt.show(e, (
                <>
                  <div className="font-semibold">{p}</div>
                  <div>{counts[i].toLocaleString()} records</div>
                  {showMetric && <div>{metricLabel}: {metricFormat(metric![i])}</div>}
                </>
              ))
            }
            onMouseLeave={tt.hide}
          />
        ))}
        <XAxis items={periods.map((p, i) => ({ x: cx(i), label: i % every === 0 ? p : "" }))} y={H - m.bottom} title="period" width={W - m.right} left={m.left} />
      </svg>
    </ChartFrame>
  );
}
