"use client";
/**
 * One check result: title, rating, plain-English finding, and its charts.
 * `CheckChart` picks the right chart component from `chart.type`, the field
 * the Python engine sets for each kind of check.
 */
import { useState } from "react";
import LevelBadge from "@/components/LevelBadge";
import DigitChart from "@/components/charts/DigitChart";
import NullChart from "@/components/charts/NullChart";
import { HBars, Heatmap, LimitBands, Scatter } from "@/components/charts/MiscCharts";
import TimelineChart from "@/components/charts/TimelineChart";
import { num, pct, pval } from "@/lib/format";
import type { CheckResult } from "@/lib/types";

const STAT_LABEL: Record<string, string> = {
  benford_first_digit: "TVD from Benford",
  last_digit: "TVD from uniform",
  round_numbers: "share of round hundreds",
  regular_spacing: "share of repeated steps",
  change_point: "weighted TVD at best split",
};

export function CheckChart({ r }: { r: CheckResult }) {
  const c = r.chart;
  if (!c) return null;
  switch (c.type) {
    case "digits": {
      const first = r.check_id === "benford_first_digit";
      return (
        <DigitChart
          labels={c.labels}
          observed={c.observed}
          expected={c.expected}
          ciLow={c.ci_low}
          ciHigh={c.ci_high}
          xTitle={first ? "first digit" : "last whole-number digit"}
          expectedLabel={first ? "Benford's Law" : "uniform (10% each)"}
          caption={r.caption}
        />
      );
    }
    case "rate_vs_null":
      return <p className="text-sm text-muted">{r.caption}</p>;
    case "timeline":
      return (
        <TimelineChart
          periods={c.periods}
          counts={c.counts}
          metric={c.share_0_or_5 ?? c.metric}
          metricLabel={c.share_0_or_5 ? "share ending in 0 or 5" : c.metric_label}
          metricFormat={(v) => (c.share_0_or_5 ? pct(v) : v.toFixed(3))}
          changes={[{ period: c.change_period, label: `change: ${c.change_period}`, strong: r.level === "strongly_unusual" }]}
          caption={r.caption}
        />
      );
    case "heatmap":
      return c.values ? (
        <Heatmap rows={c.rows} values={c.values} caption={r.caption} />
      ) : (
        <HBars items={c.rows.map((d, i) => ({ label: d, value: c.by_day[i] }))} valueLabel="records" caption="Records per day of the week." />
      );
    case "limit_bands": {
      const best = c.limits.filter((l) => l.under != null).sort((a, b) => (a.p_value ?? 1) - (b.p_value ?? 1))[0];
      return best ? <LimitBands limit={best.limit} below={best.below!} under={best.under!} over={best.over!} caption={r.caption} /> : null;
    }
    case "scatter":
      return <Scatter points={c.points} xLabel={c.x_label} yLabel={c.y_label} caption={r.caption} />;
    case "top_values":
      return (
        <HBars
          items={c.values.map((v) => ({ label: num(v.value, 2), value: v.count, note: `${pct(v.share, 1)} of rows` }))}
          valueLabel="times it appears"
          caption={r.caption}
        />
      );
    case "events":
      return c.events.length ? (
        <ul className="space-y-1 text-sm">
          {c.events.map((e) => (
            <li key={e.group + e.change_date} className="rounded-md bg-surface-2 px-3 py-2">
              <span className="font-medium">{e.group}</span>: account changed {e.change_date.slice(0, 10)}, {e.large_payments} large payment(s) up to{" "}
              {e.max_ratio.toFixed(1)}x usual{e.reverted ? ", then switched back" : ""}
            </li>
          ))}
        </ul>
      ) : null;
    case "rule_examples":
      return (
        <div className="space-y-3 text-sm">
          {c.rules.map((rule) => (
            <div key={rule.rule}>
              <div className="font-mono text-xs">{rule.rule} · holds for {pct(rule.holds, 1)} of rows</div>
              {rule.examples.length > 0 && (
                <table className="tabular mt-2 w-full max-w-md text-xs">
                  <thead className="text-faint"><tr><th className="text-left font-normal">row</th><th className="text-right font-normal">expected</th><th className="text-right font-normal">recorded</th></tr></thead>
                  <tbody>
                    {rule.examples.map((x) => (
                      <tr key={x.row} className="border-t border-line"><td>{x.row}</td><td className="text-right">{num(x.expected, 2)}</td><td className="text-right text-bad">{num(x.actual, 2)}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          ))}
        </div>
      );
    default:
      return null;
  }
}

export default function CheckCard({ r, defaultOpen = false }: { r: CheckResult; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const nullDist = r.chart && "null" in r.chart ? r.chart.null : null;

  if (r.status === "skipped") {
    return (
      <div className="rounded-lg border border-dashed border-line px-4 py-3 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-muted">{r.title}</span>
          <span className="rounded-full bg-surface-2 px-2 py-0.5 text-[11px] text-muted">skipped</span>
        </div>
        <p className="mt-1 text-faint">{r.skip_reason}</p>
      </div>
    );
  }

  return (
    <article className="rounded-xl border border-line bg-surface">
      <button onClick={() => setOpen(!open)} className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 text-left" aria-expanded={open}>
        <span className="font-medium">{r.title}</span>
        {r.column && <span className="font-mono text-xs text-muted">{r.column}</span>}
        <span className="ml-auto flex items-center gap-3">
          {r.p_value != null && <span className="tabular hidden font-mono text-xs text-muted sm:inline">p {pval(r.p_value)}{r.q_value != null && ` · q ${pval(r.q_value)}`}</span>}
          <LevelBadge level={r.level} small />
          <span className={`text-muted transition ${open ? "rotate-180" : ""}`} aria-hidden>▾</span>
        </span>
      </button>
      {open && (
        <div className="space-y-5 border-t border-line px-4 py-4">
          <p className="text-[15px] leading-relaxed">{r.finding}</p>
          <CheckChart r={r} />
          {nullDist && (
            <div>
              <h4 className="eyebrow mb-2">Probability view</h4>
              <NullChart dist={nullDist} statLabel={STAT_LABEL[r.check_id] ?? "test statistic"} />
            </div>
          )}
          {r.flagged_groups.length > 0 && (
            <ul className="space-y-1 text-sm">
              {r.flagged_groups.slice(0, 5).map((g) => (
                <li key={g.group}><span className="font-medium">{g.group}</span>: <span className="text-muted">{g.reason}</span></li>
              ))}
            </ul>
          )}
          {r.n_flagged_rows > 0 && <p className="text-xs text-faint">{num(r.n_flagged_rows)} rows flagged; see the Raw data tab.</p>}
        </div>
      )}
    </article>
  );
}
