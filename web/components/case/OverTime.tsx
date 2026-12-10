"use client";
/** Over-time tab: records per period, then each column's change-point analysis. */
import NullChart from "@/components/charts/NullChart";
import TimelineChart from "@/components/charts/TimelineChart";
import LevelBadge from "@/components/LevelBadge";
import type { CaseData } from "@/lib/data";
import { compact, pct } from "@/lib/format";

export default function OverTime({ data }: { data: CaseData }) {
  const { timeline, checks, summary } = data;
  if (!timeline) return <p className="text-muted">This dataset has no date column, so there is no timeline.</p>;
  const cps = checks.filter((r) => r.check_id === "change_point");
  const strong = timeline.change_points.filter((c) => c.level !== "consistent");

  return (
    <div className="space-y-10">
      <section className="rounded-xl border border-line bg-surface p-4">
        <h3 className="eyebrow mb-3">Records over time ({summary.resolved.date})</h3>
        <TimelineChart
          periods={timeline.periods}
          counts={timeline.counts}
          changes={strong.map((c) => ({ period: c.period, label: `${c.column} changes`, strong: c.level === "strongly_unusual" }))}
          caption={
            strong.length
              ? `Bars count records per ${timeline.freq === "M" ? "month" : timeline.freq === "W" ? "week" : "day"}. Red lines mark where a column's digit pattern changed more than chance explains.`
              : `Bars count records per ${timeline.freq === "M" ? "month" : timeline.freq === "W" ? "week" : "day"}. No column's digit pattern changed more than chance would explain.`
          }
        />
        {timeline.amount_sum && (
          <p className="mt-3 text-xs text-muted">
            Total {summary.resolved.amount} per period ranges from {compact(Math.min(...timeline.amount_sum))} to {compact(Math.max(...timeline.amount_sum))}.
          </p>
        )}
      </section>

      {cps.map((r) => (
        <section key={r.column} className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <h3 className="font-mono text-lg">{r.column}</h3>
            {r.status === "ran" ? <LevelBadge level={r.level} small /> : <span className="text-xs text-faint">skipped</span>}
          </div>
          {r.status === "skipped" ? (
            <p className="text-sm text-faint">{r.skip_reason}</p>
          ) : (
            r.chart?.type === "timeline" && (
              <>
                <p className="max-w-3xl leading-relaxed">{r.finding}</p>
                <div className="rounded-xl border border-line bg-surface p-4">
                  <TimelineChart
                    periods={r.chart.periods}
                    counts={r.chart.counts}
                    metric={r.chart.share_0_or_5 ?? r.chart.metric}
                    metricLabel={r.chart.share_0_or_5 ? "share ending in 0 or 5" : r.chart.metric_label}
                    metricFormat={(v) => (r.chart?.type === "timeline" && r.chart.share_0_or_5 ? pct(v) : v.toFixed(3))}
                    changes={[{ period: r.chart.change_period, label: `best split: ${r.chart.change_period}`, strong: r.level === "strongly_unusual" }]}
                    caption={r.caption}
                  />
                </div>
                <div className="rounded-xl border border-line bg-surface p-4">
                  <h4 className="eyebrow mb-2">Is the change bigger than chance? (permutation test)</h4>
                  <NullChart dist={r.chart.null} statLabel="weighted TVD at the best split" />
                  <p className="mt-2 text-xs text-faint">
                    Each grey bar comes from shuffling the rows&apos; digits across time (so time order means nothing) and finding the best split again.
                  </p>
                </div>
              </>
            )
          )}
        </section>
      ))}
    </div>
  );
}
