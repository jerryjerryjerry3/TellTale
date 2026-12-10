/**
 * Home page (a Server Component: rendered once at build time).
 * Reads the case index and validation metrics straight from public/data.
 */
import Link from "next/link";
import HeroScanner from "@/components/HeroScanner";
import LevelBadge from "@/components/LevelBadge";
import { getCases, getValidation } from "@/lib/data";
import { num, pct } from "@/lib/format";

const STEPS = [
  { key: "profile", title: "Profile", text: "Type every column (numeric, date, ID, category), count missing values and record each cleaning step." },
  { key: "checks", title: "Integrity checks", text: "Duplicates, impossible dates, reused IDs, bulk inserts and rows that break rules like total = qty × price." },
  { key: "tests", title: "Probability tests", text: "Benford, last digits, round numbers and change points, each with a simulated p-value, corrected for running many tests." },
  { key: "model", title: "Anomaly model", text: "Per-vendor feature table, robust z-scores and an Isolation Forest that ranks the least typical groups." },
  { key: "explanations", title: "Explanations", text: "Top three plain-English reasons per item, each compared with what a typical vendor looks like." },
  { key: "report", title: "Report", text: "Ratings per column, a ranked review list, and the charts behind every number." },
] as const;

export default function Home() {
  const cases = getCases();
  const v = getValidation();

  return (
    <>
      {/* ---------------- Hero ---------------- */}
      <section className="mx-auto grid max-w-6xl items-center gap-10 px-4 pb-16 pt-14 sm:px-6 md:grid-cols-[1.1fr_1fr] md:pt-20">
        <div>
          <p className="eyebrow">Explainable data integrity scanner</p>
          <h1 className="mt-4 font-display text-6xl leading-none tracking-tight sm:text-7xl md:text-8xl">TELLTALE</h1>
          <p className="mt-5 max-w-xl text-xl leading-snug text-muted sm:text-2xl">
            Every dataset has a fingerprint. <span className="text-ink">TELLTALE finds the ones that don&apos;t fit.</span>
          </p>
          <p className="mt-4 max-w-xl text-[15px] leading-relaxed text-muted">
            Give it any CSV. It flags records and groups that look fabricated, tampered with or generated, and shows
            the probability behind every finding in plain English.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="#cases" className="rounded-lg bg-ink px-4 py-2.5 text-sm font-medium text-bg hover:opacity-90">
              Browse case studies
            </Link>
            <Link href="/how-it-works/" className="rounded-lg border border-line bg-surface px-4 py-2.5 text-sm font-medium hover:border-ink">
              How it works
            </Link>
            <Link href="/scan/" className="rounded-lg border border-line px-4 py-2.5 text-sm font-medium text-muted hover:border-ink hover:text-ink">
              Scan your own data
            </Link>
          </div>
        </div>
        <HeroScanner />
      </section>

      {/* ---------------- Pipeline ---------------- */}
      <section className="border-y border-line bg-surface/60">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="eyebrow">The pipeline</p>
              <h2 className="mt-2 font-display text-4xl">Six steps, each tested</h2>
            </div>
            {v && (
              <Link href="/methods/" className="text-sm text-muted hover:text-ink">
                Measured on planted problems across {v.seeds.length} random datasets →
              </Link>
            )}
          </div>
          <ol className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {STEPS.map((s, i) => {
              const h = v?.headline[s.key];
              return (
                <li key={s.key} className="flex flex-col rounded-xl border border-line bg-surface p-5">
                  <div className="flex items-baseline justify-between">
                    <span className="font-mono text-xs text-faint">{String(i + 1).padStart(2, "0")}</span>
                    <span className="text-sm font-semibold">{s.title}</span>
                  </div>
                  {h && (
                    <div className="mt-5">
                      <div className="font-display text-5xl leading-none">{pct(h.value)}</div>
                      <div className="mt-1 text-xs font-medium uppercase tracking-wider text-muted">{h.metric}</div>
                      <p className="mt-2 text-xs text-faint">{h.support}</p>
                    </div>
                  )}
                  <p className="mt-4 border-t border-line pt-4 text-sm leading-relaxed text-muted">{s.text}</p>
                </li>
              );
            })}
          </ol>
        </div>
      </section>

      {/* ---------------- Case studies ---------------- */}
      <section id="cases" className="mx-auto max-w-6xl scroll-mt-20 px-4 py-16 sm:px-6">
        <p className="eyebrow">Case studies</p>
        <h2 className="mt-2 font-display text-4xl">Open a case</h2>
        <div className="mt-8 grid gap-4 md:grid-cols-3">
          {cases.map((c) => (
            <Link key={c.id} href={`/cases/${c.id}/`} className="group flex flex-col rounded-xl border border-line bg-surface p-5 transition hover:border-ink">
              <div className="flex items-center justify-between gap-2">
                <span className="eyebrow">{c.synthetic ? "Synthetic · planted problems" : "Real public data"}</span>
              </div>
              <h3 className="mt-3 text-lg font-semibold leading-snug">{c.name}</h3>
              <p className="mt-2 line-clamp-3 text-sm text-muted">{c.description}</p>
              <dl className="tabular mt-5 grid grid-cols-3 gap-2 border-t border-line pt-4 text-sm">
                <div>
                  <dt className="text-xs text-faint">Rows</dt>
                  <dd className="font-medium">{num(c.n_rows)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-faint">{c.n_groups ? "Groups" : "Columns"}</dt>
                  <dd className="font-medium">{num(c.n_groups ?? c.n_cols)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-faint">Flags</dt>
                  <dd className="font-medium">{num(c.counts.flagged_items)}</dd>
                </div>
              </dl>
              <div className="mt-4 flex items-center justify-between">
                <LevelBadge level={c.rating} small />
                <span className="text-sm font-medium text-accent group-hover:underline">open case →</span>
              </div>
            </Link>
          ))}
        </div>
      </section>
    </>
  );
}
