"use client";
/**
 * The probability view: TELLTALE's key visual.
 *
 * The grey histogram shows what the test statistic (e.g. TVD) looks like in
 * thousands of simulated datasets where nothing is wrong (the null
 * hypothesis). The red line is the real data's value. The shaded tail is
 * every simulation at least as extreme as the real data: its share is the
 * p-value.
 */
import { pSentence } from "@/lib/format";
import type { NullDist } from "@/lib/types";
import { ChartFrame, LegendSwatch, XAxis, YAxis, linear, ticks, useTooltip } from "./core";

export default function NullChart({ dist, statLabel, height = 200 }: { dist: NullDist; statLabel: string; height?: number }) {
  const W = 560, H = height, m = { top: 26, right: 12, bottom: 42, left: 46 };
  const { bin_edges: edges, counts, observed, reps, p_value } = dist;
  const lo = edges[0], hi = edges[edges.length - 1];
  const x = linear([lo, hi], [m.left, W - m.right]);
  const top = Math.max(...counts) * 1.1 || 1;
  const y = linear([0, top], [H - m.bottom, m.top]);
  const tt = useTooltip();
  const fmt = (v: number) => (Math.abs(v) < 0.01 ? v.toFixed(4) : v < 1 ? v.toFixed(3) : v.toFixed(2));
  const xt = ticks(lo, hi, 5);

  return (
    <ChartFrame
      tooltip={tt.node}
      caption={pSentence(p_value, reps)}
      legend={
        <>
          <LegendSwatch color="var(--c-null)" label={`${statLabel} in ${reps.toLocaleString()} simulated natural datasets`} />
          <LegendSwatch color="var(--c-tail)" label="as or more extreme than the real data" />
        </>
      }
    >
      <svg viewBox={`0 0 ${W} ${H}`} className="chart w-full" role="img" aria-label={`Simulated null distribution of ${statLabel} with the observed value marked`}>
        <YAxis scale={y} values={ticks(0, top, 3)} width={W - m.right} left={m.left} format={(v) => (v >= 1000 ? `${v / 1000}k` : String(v))} title="simulations" />
        {counts.map((c, i) => {
          const x0 = x(edges[i]), x1 = x(edges[i + 1]);
          const inTail = edges[i + 1] > observed;
          return (
            <rect
              key={i}
              x={x0 + 0.5}
              y={y(c)}
              width={Math.max(x1 - x0 - 1, 0.5)}
              height={y(0) - y(c)}
              fill={inTail ? "var(--c-tail)" : "var(--c-null)"}
              opacity={inTail ? 0.75 : 1}
              onMouseMove={(e) =>
                tt.show(e, (
                  <>
                    <div>{statLabel} {fmt(edges[i])}–{fmt(edges[i + 1])}</div>
                    <div className="font-semibold">{c.toLocaleString()} simulations</div>
                  </>
                ))
              }
              onMouseLeave={tt.hide}
            />
          );
        })}
        <line x1={x(observed)} x2={x(observed)} y1={m.top - 6} y2={H - m.bottom} stroke="var(--c-tail)" strokeWidth={2.5} />
        <text x={x(observed)} y={m.top - 10} textAnchor={x(observed) > W - 120 ? "end" : "middle"} style={{ fill: "var(--c-tail)", fontWeight: 600 }}>
          real data: {fmt(observed)}
        </text>
        <XAxis items={xt.map((t) => ({ x: x(t), label: fmt(t) }))} y={H - m.bottom} title={statLabel} width={W - m.right} left={m.left} />
      </svg>
    </ChartFrame>
  );
}
