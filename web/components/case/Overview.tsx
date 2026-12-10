"use client";
/** Overview tab: key numbers, written summary, per-column ratings, top findings. */
import LevelBadge, { LevelIcon } from "@/components/LevelBadge";
import type { CaseData } from "@/lib/data";
import { LEVEL_TEXT, num } from "@/lib/format";
import type { Level } from "@/lib/types";

const KIND_LABEL = { numeric: "numeric", categorical: "category", datetime: "date/time", id: "ID" } as const;
const LEVEL_TEXT_COLOR: Record<Level, string> = { consistent: "text-ok", worth_a_look: "text-warn", strongly_unusual: "text-bad" };

export default function Overview({ data, onOpen }: { data: CaseData; onOpen: (tab: string) => void }) {
  const { summary, profile, checks } = data;
  const c = summary.counts;
  const stats = [
    { label: "Strongly unusual", value: c.strongly_unusual, cls: "text-bad" },
    { label: "Worth a look", value: c.worth_a_look, cls: "text-warn" },
    { label: "Flagged items", value: c.flagged_items, cls: "" },
    { label: "Rows flagged by checks", value: c.flagged_rows, cls: "" },
  ];

  return (
    <div className="grid gap-8 lg:grid-cols-[1.4fr_1fr]">
      <div className="space-y-8">
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {stats.map((s) => (
            <div key={s.label} className="rounded-xl border border-line bg-surface p-4">
              <dd className={`tabular font-display text-4xl leading-none ${s.cls}`}>{num(s.value)}</dd>
              <dt className="mt-2 text-xs text-muted">{s.label}</dt>
            </div>
          ))}
        </dl>

        <section>
          <h2 className="eyebrow">Summary</h2>
          <p className="mt-3 text-[17px] leading-relaxed">{summary.summary}</p>
        </section>

        <section>
          <h2 className="eyebrow">Top findings</h2>
          <ul className="mt-3 space-y-3">
            {summary.top_findings.length === 0 && <li className="text-muted">Nothing beyond what chance would explain.</li>}
            {summary.top_findings.map((f) => (
              <li key={f.check + f.column} className="rounded-xl border border-line bg-surface p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{f.title}</span>
                  {f.column && <span className="font-mono text-xs text-muted">{f.column}</span>}
                  <span className="ml-auto"><LevelBadge level={f.level} small /></span>
                </div>
                <p className="mt-2 text-sm leading-relaxed text-muted">{f.finding}</p>
              </li>
            ))}
          </ul>
          <div className="mt-4 flex gap-4 text-sm">
            <button className="text-accent hover:underline" onClick={() => onOpen("flagged")}>See flagged items →</button>
            <button className="text-accent hover:underline" onClick={() => onOpen("columns")}>All column checks →</button>
          </div>
        </section>
      </div>

      <aside>
        <h2 className="eyebrow">Integrity by column</h2>
        <ul className="mt-3 divide-y divide-line rounded-xl border border-line bg-surface">
          {profile.columns.map((col) => {
            const level = summary.column_ratings[col.name] ?? "consistent";
            const n = checks.filter((r) => r.column === col.name && r.status === "ran").length;
            return (
              <li key={col.name} className="flex items-center gap-3 px-4 py-2.5 text-sm">
                <span className={LEVEL_TEXT_COLOR[level]} title={LEVEL_TEXT[level]}><LevelIcon level={level} /></span>
                <span className="min-w-0 flex-1 truncate font-mono text-[13px]">{col.name}</span>
                <span className="text-xs text-faint">{KIND_LABEL[col.kind]}</span>
                <span className="w-24 text-right text-xs text-muted">{n ? LEVEL_TEXT[level] : "not tested"}</span>
              </li>
            );
          })}
        </ul>
        <p className="mt-3 text-xs leading-relaxed text-faint">
          Each column shows its most unusual result. <span className="text-ok">Consistent</span> = within what chance explains;{" "}
          <span className="text-warn">worth a look</span> = p &lt; 0.01 and a meaningful effect;{" "}
          <span className="text-bad">strongly unusual</span> = p &lt; 0.001, a large effect, and still significant after correcting for the number of tests.
        </p>
      </aside>
    </div>
  );
}
