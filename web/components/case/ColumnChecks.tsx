"use client";
/**
 * Column checks tab: one section per column (profile + histogram + every
 * check, including skipped ones and why), then dataset-level checks.
 */
import Histogram from "@/components/charts/Histogram";
import type { CaseData } from "@/lib/data";
import { num, pct } from "@/lib/format";
import CheckCard from "./CheckCard";

export default function ColumnChecks({ data }: { data: CaseData }) {
  const { profile, checks } = data;
  const datasetLevel = checks.filter((r) => r.column === null || !profile.columns.some((c) => c.name === r.column));
  const order = { strongly_unusual: 0, worth_a_look: 1, consistent: 2 } as const;
  const sortChecks = (a: (typeof checks)[number], b: (typeof checks)[number]) =>
    (a.status === "skipped" ? 3 : order[a.level]) - (b.status === "skipped" ? 3 : order[b.level]);

  return (
    <div className="space-y-12">
      {profile.columns.map((col) => {
        const own = checks.filter((r) => r.column === col.name).sort(sortChecks);
        const s = col.summary as Record<string, number>;
        return (
          <section key={col.name} className="grid gap-6 lg:grid-cols-[18rem_1fr]">
            <div>
              <h3 className="font-mono text-lg">{col.name}</h3>
              <p className="mt-1 text-xs uppercase tracking-wider text-faint">{col.kind}</p>
              <dl className="tabular mt-3 grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
                <dt className="text-muted">missing</dt><dd>{pct(col.pct_missing / 100, 1)}</dd>
                <dt className="text-muted">distinct</dt><dd>{num(col.n_unique)}</dd>
                {col.kind === "numeric" && s.median != null && (
                  <>
                    <dt className="text-muted">median</dt><dd>{num(s.median, 2)}</dd>
                    <dt className="text-muted">1st–99th pct</dt><dd>{num(s.p01, 0)} – {num(s.p99, 0)}</dd>
                  </>
                )}
                {col.kind === "datetime" && col.summary.min != null && (
                  <>
                    <dt className="text-muted">from</dt><dd>{String(col.summary.min).slice(0, 10)}</dd>
                    <dt className="text-muted">to</dt><dd>{String(col.summary.max).slice(0, 10)}</dd>
                  </>
                )}
              </dl>
              {col.cleaning.length > 0 && (
                <ul className="mt-3 space-y-1 text-xs text-muted">
                  {col.cleaning.map((n) => <li key={n}>• {n}</li>)}
                </ul>
              )}
            </div>
            <div className="min-w-0 space-y-3">
              {col.histogram && (
                <div className="rounded-xl border border-line bg-surface p-4">
                  <Histogram
                    linearData={col.histogram.linear}
                    logData={col.histogram.log}
                    xTitle={col.name}
                    caption={`How ${col.name} is distributed. Most money-like data is skewed: many small values, a few large ones; the log scale spreads them out.`}
                  />
                </div>
              )}
              {own.length === 0 && <p className="text-sm text-faint">No checks apply to this kind of column on its own.</p>}
              {own.map((r) => <CheckCard key={r.check_id + r.column} r={r} defaultOpen={r.level !== "consistent" && r.status === "ran"} />)}
            </div>
          </section>
        );
      })}

      <section>
        <h3 className="font-display text-2xl">Dataset-level checks</h3>
        <p className="mt-1 text-sm text-muted">Checks that look across columns, rows or groups.</p>
        <div className="mt-4 space-y-3">
          {datasetLevel.sort(sortChecks).map((r) => <CheckCard key={r.check_id + r.column} r={r} defaultOpen={r.level !== "consistent" && r.status === "ran"} />)}
        </div>
      </section>
    </div>
  );
}
