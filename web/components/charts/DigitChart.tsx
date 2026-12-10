"use client";
/**
 * Observed vs expected digit shares (Benford first digit, or last digit vs
 * the uniform 10% line). Bars = observed, orange marks = expected, whiskers
 * = 95% bootstrap confidence intervals for the observed share.
 */
import { ChartFrame, LegendSwatch, XAxis, YAxis, linear, ticks, useTooltip } from "./core";

interface Props {
  labels: string[];
  observed: number[];
  expected: number[];
  ciLow?: number[];
  ciHigh?: number[];
  xTitle: string;
  expectedLabel: string;
  caption?: string;
  height?: number;
}

export default function DigitChart({ labels, observed, expected, ciLow, ciHigh, xTitle, expectedLabel, caption, height = 230 }: Props) {
  const W = 560, H = height, m = { top: 10, right: 8, bottom: 42, left: 46 };
  const top = Math.max(...observed, ...expected, ...(ciHigh ?? [])) * 1.12;
  const y = linear([0, top], [H - m.bottom, m.top]);
  const band = (W - m.left - m.right) / labels.length;
  const bw = band * 0.62;
  const tt = useTooltip();
  const uniformLine = expected.every((e) => Math.abs(e - expected[0]) < 1e-9);

  return (
    <ChartFrame
      caption={caption}
      tooltip={tt.node}
      legend={
        <>
          <LegendSwatch color="var(--c-observed)" label="observed share" />
          <LegendSwatch color="var(--c-expected)" label={expectedLabel} line />
          {ciLow && <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-px bg-ink" />95% bootstrap interval</span>}
        </>
      }
    >
      <svg viewBox={`0 0 ${W} ${H}`} className="chart w-full" role="img" aria-label={`${xTitle}: observed vs ${expectedLabel}`}>
        <YAxis scale={y} values={ticks(0, top, 4)} width={W - m.right} left={m.left} format={(v) => `${Math.round(v * 100)}%`} title="share of values" />
        {uniformLine && (
          <line x1={m.left} x2={W - m.right} y1={y(expected[0])} y2={y(expected[0])} stroke="var(--c-expected)" strokeWidth={2} strokeDasharray="5 4" />
        )}
        {labels.map((lab, i) => {
          const cx = m.left + band * (i + 0.5);
          return (
            <g
              key={lab}
              onMouseMove={(e) =>
                tt.show(e, (
                  <>
                    <div className="font-semibold">Digit {lab}</div>
                    <div>Observed: {(observed[i] * 100).toFixed(1)}%</div>
                    <div>Expected: {(expected[i] * 100).toFixed(1)}%</div>
                    {ciLow && ciHigh && <div className="text-muted">95% CI: {(ciLow[i] * 100).toFixed(1)}–{(ciHigh[i] * 100).toFixed(1)}%</div>}
                  </>
                ))
              }
              onMouseLeave={tt.hide}
            >
              <rect x={cx - band / 2} y={m.top} width={band} height={H - m.top - m.bottom} fill="transparent" />
              <rect x={cx - bw / 2} y={y(observed[i])} width={bw} height={y(0) - y(observed[i])} rx={2} fill="var(--c-observed)" />
              {ciLow && ciHigh && (
                <g stroke="var(--ink)" strokeWidth={1.2}>
                  <line x1={cx} x2={cx} y1={y(ciLow[i])} y2={y(ciHigh[i])} />
                  <line x1={cx - 4} x2={cx + 4} y1={y(ciLow[i])} y2={y(ciLow[i])} />
                  <line x1={cx - 4} x2={cx + 4} y1={y(ciHigh[i])} y2={y(ciHigh[i])} />
                </g>
              )}
              {!uniformLine && (
                <line x1={cx - bw / 2 - 3} x2={cx + bw / 2 + 3} y1={y(expected[i])} y2={y(expected[i])} stroke="var(--c-expected)" strokeWidth={3} strokeLinecap="round" />
              )}
            </g>
          );
        })}
        <XAxis items={labels.map((l, i) => ({ x: m.left + band * (i + 0.5), label: l }))} y={H - m.bottom} title={xTitle} width={W - m.right} left={m.left} />
      </svg>
    </ChartFrame>
  );
}
