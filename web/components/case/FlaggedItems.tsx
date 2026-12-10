"use client";
/**
 * Flagged items tab: a ranked table on the left; selecting a row opens its
 * details on the right: reasons, feature values vs the typical range, its
 * own Benford chart, and the anomaly score distribution.
 */
import { useEffect, useMemo, useState } from "react";
import LevelBadge from "@/components/LevelBadge";
import DigitChart from "@/components/charts/DigitChart";
import Histogram from "@/components/charts/Histogram";
import RangeBars from "@/components/charts/RangeBars";
import { num } from "@/lib/format";
import type { FlaggedItem, ModelInfo } from "@/lib/types";
import { useJson } from "./useJson";

export default function FlaggedItems({ caseId, model, focus }: { caseId: string; model: ModelInfo | null; focus: string | null }) {
  const { data: items, error } = useJson<FlaggedItem[]>(`/data/${caseId}/flagged.json`);
  const [selected, setSelected] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (focus) setSelected(focus);
    else if (items && !selected) setSelected(items[0]?.id ?? null);
  }, [items, focus]); // eslint-disable-line react-hooks/exhaustive-deps

  const shown = useMemo(
    () => (items ?? []).filter((e) => e.label.toLowerCase().includes(query.toLowerCase())).slice(0, 200),
    [items, query],
  );

  if (error) return <p className="text-bad">Could not load flagged items: {error}</p>;
  if (!items) return <p className="text-muted">Loading flagged items…</p>;
  if (!items.length) return <p className="text-muted">Nothing was flagged.</p>;
  const item = items.find((e) => e.id === selected) ?? items[0];

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,26rem)_1fr]">
      {/* ---------- ranked list ---------- */}
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={`Filter ${items.length} items…`}
            className="w-full rounded-md border border-line bg-surface px-3 py-1.5 text-sm outline-none focus:border-ink"
          />
        </div>
        <p className="mt-2 text-xs text-faint">
          Ranked by anomaly score, with a boost for each specific check that flagged the item.
          {items.length > 200 && " Showing the top 200."}
        </p>
        <div className="mt-2 max-h-[70vh] overflow-auto rounded-xl border border-line bg-surface">
          <table className="tabular w-full text-sm">
            <thead className="sticky top-0 bg-surface text-left text-xs text-faint">
              <tr><th className="px-3 py-2 font-normal">#</th><th className="px-2 py-2 font-normal">item</th><th className="px-2 py-2 text-right font-normal">score</th><th className="px-3 py-2 text-right font-normal">checks</th></tr>
            </thead>
            <tbody>
              {shown.map((e) => (
                <tr
                  key={e.id}
                  onClick={() => setSelected(e.id)}
                  className={`cursor-pointer border-t border-line ${e.id === item.id ? "bg-surface-2" : "hover:bg-surface-2/60"}`}
                  aria-selected={e.id === item.id}
                >
                  <td className="px-3 py-2 text-faint">{e.rank}</td>
                  <td className="max-w-[14rem] truncate px-2 py-2 font-medium">{e.label}</td>
                  <td className="px-2 py-2 text-right font-mono text-xs">{e.anomaly_score.toFixed(3)}</td>
                  <td className="px-3 py-2 text-right text-xs">{e.checks.length || "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* ---------- detail ---------- */}
      <div className="min-w-0 space-y-6">
        <div>
          <p className="eyebrow">Rank {item.rank} · {item.kind === "group" ? `${num(item.n_rows)} rows` : "single row"}</p>
          <h2 className="mt-1 font-display text-3xl">{item.label}</h2>
          <p className="tabular mt-1 font-mono text-xs text-muted">
            anomaly score {item.anomaly_score.toFixed(3)} · less typical than {(100 * item.score_percentile).toFixed(0)}% of{" "}
            {item.kind === "group" ? "groups" : "rows"}
            {item.total != null && ` · total $${num(item.total)}`}
            {item.flagged_by_model ? " · flagged by model" : ""}
          </p>
        </div>

        {item.checks.length > 0 && (
          <section>
            <h3 className="eyebrow mb-2">Flagged by checks</h3>
            <ul className="space-y-2">
              {item.checks.map((c, i) => (
                <li key={i} className="flex gap-3 rounded-lg border border-line bg-surface px-3 py-2 text-sm">
                  <span className="shrink-0 self-start pt-0.5"><LevelBadge level={c.level} small /></span>
                  <span><span className="font-medium">{c.title}:</span> <span className="text-muted">{c.text}</span></span>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section>
          <h3 className="eyebrow mb-2">Why the model finds it unusual</h3>
          <ol className="space-y-2">
            {item.reasons.map((r, i) => (
              <li key={r.feature} className="flex gap-3 text-[15px] leading-snug">
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-ink text-[11px] font-semibold text-bg">{i + 1}</span>
                <span>{r.text.charAt(0).toUpperCase() + r.text.slice(1)}.</span>
              </li>
            ))}
          </ol>
        </section>

        <section className="rounded-xl border border-line bg-surface p-4">
          <h3 className="eyebrow mb-3">Feature values vs typical range</h3>
          <RangeBars
            features={[...item.features].sort((a, b) => b.z - a.z)}
            caption="Each row compares this item (dot) with all others: the grey band holds the middle 90%. Red dots are unusually high (or low) in the direction that raises suspicion."
          />
        </section>

        {item.benford && item.benford.n > 0 && (
          <section className="rounded-xl border border-line bg-surface p-4">
            <h3 className="eyebrow mb-3">Its own first digits ({num(item.benford.n)} amounts)</h3>
            <DigitChart
              labels={item.benford.labels}
              observed={item.benford.observed}
              expected={item.benford.expected}
              xTitle="first digit"
              expectedLabel="Benford's Law"
              height={190}
              caption={item.benford.n < 50 ? "With this few amounts, digit shares bounce around a lot even for natural data, so treat this chart as a hint only." : "How this item's amounts start, compared with Benford's Law."}
            />
          </section>
        )}

        {model && (
          <section className="rounded-xl border border-line bg-surface p-4">
            <h3 className="eyebrow mb-3">Where it sits among all {num(model.n_items)} {model.mode === "group" ? "groups" : "rows"}</h3>
            <Histogram
              linearData={model.histogram}
              xTitle="anomaly score (higher = easier to isolate)"
              marker={{ value: item.anomaly_score, label: "this item" }}
              caption={model.caption}
            />
          </section>
        )}
      </div>
    </div>
  );
}
