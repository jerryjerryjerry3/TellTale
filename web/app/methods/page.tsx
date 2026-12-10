/**
 * Methods Lab: how well does TELLTALE find problems we planted ourselves?
 * All numbers come from validate.py (web/public/data/validation.json).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { getValidation } from "@/lib/data";
import { num, pct } from "@/lib/format";
import type { Stat } from "@/lib/types";

export const metadata: Metadata = { title: "Methods Lab · TELLTALE" };

const CHECK_NAMES: Record<string, string> = {
  duplicates: "Exact / near duplicates",
  id_integrity: "ID integrity (reused IDs)",
  cross_column: "Cross-column rules",
  just_under_limit: "Just under approval limit",
  new_vendor_ramp: "New vendor ramp-up",
  bank_change_large: "Bank change → large payments",
  timing_clusters: "Timing clusters (bulk insert)",
};

/** A 0-100% bar with a thin line showing the min–max across seeds. */
function Meter({ s }: { s: Stat }) {
  if (s.mean == null) return <span className="text-faint">–</span>;
  return (
    <div className="flex items-center gap-2">
      <div className="relative h-2 w-24 rounded-full bg-surface-2" aria-hidden>
        <div className="absolute inset-y-0 left-0 rounded-full bg-[var(--c-observed)]" style={{ width: `${s.mean * 100}%` }} />
        {s.min != null && s.max != null && s.max > s.min && (
          <div className="absolute top-1/2 h-px bg-ink" style={{ left: `${s.min * 100}%`, width: `${(s.max - s.min) * 100}%` }} />
        )}
      </div>
      <span className="tabular w-11 text-right font-mono text-xs">{pct(s.mean)}</span>
    </div>
  );
}

export default function MethodsPage() {
  const v = getValidation();
  if (!v) return <div className="mx-auto max-w-3xl px-4 py-16">Run <code>python validate.py</code> to generate validation results.</div>;
  const c = v.confusion;
  const total = c.tp + c.fp + c.fn + c.tn;

  return (
    <div className="mx-auto max-w-6xl px-4 pb-10 pt-12 sm:px-6">
      <p className="eyebrow">Methods Lab</p>
      <h1 className="mt-2 font-display text-5xl">Does it find what we hid?</h1>
      <p className="mt-4 max-w-3xl text-lg leading-relaxed text-muted">
        We can&apos;t check TELLTALE against real fraud labels, so we built datasets where we know the answer. For each of{" "}
        {v.seeds.length} random seeds, <code className="font-mono text-sm">generate_fake_data.py</code> creates 150 normal vendors and plants
        six kinds of problems, plus a sales dataset tampered from May 2024. TELLTALE scans them blind, and{" "}
        <code className="font-mono text-sm">validate.py</code> compares its flags with the answer key. We also scan a clean copy with every
        planted problem removed, to count false alarms.
      </p>

      {/* ---------- headline ---------- */}
      <dl className="mt-10 grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          { label: "Planted vendors found", value: pct(v.final.recall), sub: `${c.tp} of ${c.tp + c.fn} across all seeds` },
          { label: "Of each top-5 list is planted", value: pct(v.precision_at_5.mean), sub: "precision of the first five items" },
          { label: "False alarms on clean data", value: pct(v.clean.false_alarm_rate, 1), sub: `${v.clean.false_alarms} of ${num(v.clean.checks_ran)} check runs` },
          { label: "Change point, exact month", value: pct(v.change_point.exact_month_rate), sub: `true change: ${v.change_point.per_seed[0]?.true}` },
        ].map((s) => (
          <div key={s.label} className="rounded-xl border border-line bg-surface p-4">
            <dd className="font-display text-5xl leading-none">{s.value}</dd>
            <dt className="mt-2 text-sm font-medium">{s.label}</dt>
            <p className="mt-1 text-xs text-faint">{s.sub}</p>
          </div>
        ))}
      </dl>

      {/* ---------- per check ---------- */}
      <section className="mt-14">
        <h2 className="font-display text-3xl">Each check against its target</h2>
        <p className="mt-2 max-w-3xl text-sm text-muted">
          <b>Precision</b>: of the rows (or vendors) a check flagged, how many were planted? <b>Recall</b>: of the planted ones, how many did it
          flag? Bars show the average over seeds; the thin line spans the worst to best seed.
        </p>
        <div className="mt-5 overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-faint">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Check</th>
                <th className="px-4 py-2 font-normal">Looks for</th>
                <th className="px-4 py-2 font-normal">Unit</th>
                <th className="px-4 py-2 font-normal">Precision</th>
                <th className="px-4 py-2 font-normal">Recall</th>
              </tr>
            </thead>
            <tbody>
              {v.checks.map((r) => (
                <tr key={r.check + r.unit + r.target} className="border-t border-line">
                  <td className="px-4 py-2.5 font-medium">{CHECK_NAMES[r.check] ?? r.check}</td>
                  <td className="px-4 py-2.5 text-muted">{r.target_label}</td>
                  <td className="px-4 py-2.5 text-muted">{r.unit}</td>
                  <td className="px-4 py-2.5"><Meter s={r.precision} /></td>
                  <td className="px-4 py-2.5"><Meter s={r.recall} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* ---------- planted vendors ---------- */}
      <section className="mt-14 grid gap-8 lg:grid-cols-[1.5fr_1fr]">
        <div>
          <h2 className="font-display text-3xl">Where planted vendors land in the ranking</h2>
          <p className="mt-2 text-sm text-muted">
            Each dot is one seed: the planted vendor&apos;s position in the final ranked review list (1 = top). The anomaly model sees all
            ~153 vendors; a reviewer would start at the top.
          </p>
          <div className="mt-5 space-y-5 rounded-xl border border-line bg-surface p-5">
            {v.planted.map((p) => (
              <div key={p.kind}>
                <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                  <span className="font-medium">{p.label}</span>
                  <span className="text-xs text-muted">
                    median rank {p.median_rank ?? "–"} · in top 10: {pct(p.top10_rate)} · right reason: {pct(p.reason_match_rate)}
                  </span>
                </div>
                <svg viewBox="0 0 400 36" className="chart mt-1 w-full" role="img" aria-label={`${p.label}: ranks ${p.ranks.join(", ")}`}>
                  <line x1={10} x2={390} y1={13} y2={13} stroke="var(--line)" />
                  {[1, 5, 10, 15, 20].map((t) => (
                    <g key={t}>
                      <line x1={10 + (t - 1) * 20} x2={10 + (t - 1) * 20} y1={9} y2={17} stroke="var(--line)" />
                      <text x={10 + (t - 1) * 20} y={32} textAnchor="middle" style={{ fontSize: 9 }}>{t}</text>
                    </g>
                  ))}
                  {p.ranks.map((r, i) => (
                    <circle key={i} cx={10 + ((r ?? 20) - 1) * 20} cy={13 - (i % 3) * 3 + 3} r={4} fill={r ? "var(--c-observed)" : "var(--c-tail)"} opacity={0.75} />
                  ))}
                </svg>
              </div>
            ))}
          </div>
        </div>

        <div>
          <h2 className="font-display text-3xl">Confusion matrix</h2>
          <p className="mt-2 text-sm text-muted">Vendors in the final flagged list vs planted vendors, summed over {v.seeds.length} seeds ({num(total)} vendors).</p>
          <table className="tabular mt-5 w-full border-collapse text-center text-sm">
            <thead>
              <tr>
                <th />
                <th className="px-2 pb-2 text-xs font-normal text-muted">flagged</th>
                <th className="px-2 pb-2 text-xs font-normal text-muted">not flagged</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th className="pr-3 text-right text-xs font-normal text-muted">planted</th>
                <td className="border border-line bg-ok-bg p-4"><div className="font-display text-3xl text-ok">{c.tp}</div><div className="text-xs text-muted">true positives</div></td>
                <td className="border border-line p-4"><div className="font-display text-3xl">{c.fn}</div><div className="text-xs text-muted">missed</div></td>
              </tr>
              <tr>
                <th className="pr-3 text-right text-xs font-normal text-muted">normal</th>
                <td className="border border-line bg-warn-bg p-4"><div className="font-display text-3xl text-warn">{c.fp}</div><div className="text-xs text-muted">false positives</div></td>
                <td className="border border-line p-4"><div className="font-display text-3xl">{num(c.tn)}</div><div className="text-xs text-muted">true negatives</div></td>
              </tr>
            </tbody>
          </table>
          <p className="mt-3 text-xs leading-relaxed text-faint">
            Precision {pct(v.final.precision)} is by design: the model flags its least-typical 5% (about 8 of 153 vendors) for a human to
            review, and only 4 problems are planted. What matters for a reviewer is that planted vendors rank first:{" "}
            {pct(v.precision_at_5.mean)} of each top-5 list is planted.
          </p>
        </div>
      </section>

      {/* ---------- false alarms + change points ---------- */}
      <section className="mt-14 grid gap-8 md:grid-cols-2">
        <div>
          <h2 className="font-display text-3xl">False alarms on clean data</h2>
          <p className="mt-2 text-sm text-muted">
            With every planted problem removed, {pct(v.clean.false_alarm_rate, 1)} of check runs still rated something worth a look. Before
            the multiple-testing correction, {v.clean.raw_p_below_001} of {v.clean.tests_with_p} tests had p &lt; 0.01, about what chance
            predicts ({pct(0.01)}).
          </p>
          <ul className="mt-4 space-y-1.5 text-sm">
            {Object.entries(v.clean.alarms_by_check).map(([k, n]) => (
              <li key={k} className="flex justify-between rounded-md bg-surface px-3 py-2"><span>{k}</span><span className="tabular text-muted">{n} of {v.seeds.length} seeds</span></li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-faint">
            These are real coincidences in honest data: two payments of the same amount to the same vendor within 30 days, or a large
            payment shortly after a legitimate bank change. That&apos;s why findings say &quot;worth a look&quot;, never &quot;fraud&quot;.
          </p>
        </div>
        <div>
          <h2 className="font-display text-3xl">Change-point accuracy</h2>
          <p className="mt-2 text-sm text-muted">
            The sales data is tampered from {v.change_point.per_seed[0]?.true}. The over-time check searches every month for the split where
            the last-digit pattern changes most, then runs a permutation test.
          </p>
          <table className="tabular mt-4 w-full text-sm">
            <thead className="text-left text-xs text-faint"><tr><th className="py-1 font-normal">seed</th><th className="font-normal">found</th><th className="font-normal">months off</th><th className="text-right font-normal">p-value</th></tr></thead>
            <tbody>
              {v.change_point.per_seed.map((s) => (
                <tr key={s.seed} className="border-t border-line">
                  <td className="py-1.5">{s.seed}</td><td>{s.found}</td><td>{s.months_off}</td>
                  <td className="text-right font-mono text-xs">{s.p_value < 0.0011 ? "< 0.001" : s.p_value.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-faint">
            Row-level model on the tampered sales data: {pct(v.sales_model_top500_precision.mean)} of its top-500 rows are tampered rows.
          </p>
        </div>
      </section>

      <section className="mt-14 rounded-xl border border-line bg-surface-2 p-6 text-sm leading-relaxed text-muted">
        <h2 className="font-display text-2xl text-ink">What this does and doesn&apos;t show</h2>
        <p className="mt-2">
          These problems were planted by the same person who wrote the checks, so this measures whether each check works as designed, not how
          it would fare against a careful, adaptive fraudster. Real data also has legitimate structure (fixed fees, refunds, seasonal swings)
          that our synthetic vendors don&apos;t. The{" "}
          <Link className="text-accent underline" href="/cases/chicago-payments-2023/">Chicago case study</Link> shows what that looks like, and{" "}
          <Link className="text-accent underline" href="/how-it-works/#limitations">How it works</Link> lists the limitations.
        </p>
        <p className="mt-3 text-xs text-faint">Generated {v.generated_at.slice(0, 10)} from seeds {v.seeds.join(", ")}.</p>
      </section>
    </div>
  );
}
