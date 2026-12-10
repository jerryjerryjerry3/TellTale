"use client";
/**
 * The case-study page body: a header plus five tabs.
 *
 * Tab choice is stored in the URL hash (#flagged), so a link can open a
 * specific tab and the back button works. Big files (flagged.json,
 * rows.json) are fetched only when their tab is first opened.
 */
import { useEffect, useState } from "react";
import LevelBadge from "@/components/LevelBadge";
import type { CaseData } from "@/lib/data";
import { num } from "@/lib/format";
import ColumnChecks from "./ColumnChecks";
import FlaggedItems from "./FlaggedItems";
import Overview from "./Overview";
import OverTime from "./OverTime";
import RawExplorer from "./RawExplorer";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "columns", label: "Column checks" },
  { id: "flagged", label: "Flagged items" },
  { id: "time", label: "Over time" },
  { id: "data", label: "Raw data" },
] as const;
type TabId = (typeof TABS)[number]["id"];

export default function CaseView({ data }: { data: CaseData }) {
  const { summary } = data;
  const [tab, setTab] = useState<TabId>("overview");
  // When a flagged item is clicked in the explorer (or vice versa) we jump tabs.
  const [focusItem, setFocusItem] = useState<string | null>(null);

  useEffect(() => {
    const fromHash = () => {
      const h = window.location.hash.slice(1) as TabId;
      if (TABS.some((t) => t.id === h)) setTab(h);
    };
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, []);

  function go(t: TabId) {
    setTab(t);
    history.replaceState(null, "", `#${t}`);
  }

  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
      <header className="pb-6 pt-10">
        <p className="eyebrow">{summary.synthetic ? "Synthetic case · planted problems" : "Real public data"}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
          <h1 className="font-display text-4xl leading-tight sm:text-5xl">{summary.name}</h1>
          <LevelBadge level={summary.rating} />
        </div>
        <p className="mt-3 max-w-3xl text-muted">{summary.description}</p>
        <p className="tabular mt-3 font-mono text-xs text-faint">
          {num(summary.n_rows)} {summary.row_label} · {summary.n_cols} columns
          {summary.n_groups ? ` · ${num(summary.n_groups)} ${summary.resolved.group}s` : ""} · {summary.counts.checks_ran} checks ran ·{" "}
          {summary.counts.checks_skipped} skipped
          {summary.source && (
            <>
              {" · "}
              {summary.source.startsWith("http") ? <a className="underline" href={summary.source}>source</a> : summary.source}
            </>
          )}
        </p>
        <p className="mt-4 rounded-lg border border-line bg-surface-2 px-3 py-2 text-xs text-muted">{summary.disclaimer}</p>
      </header>

      <div role="tablist" className="sticky top-14 z-20 -mx-4 flex gap-1 overflow-x-auto border-b border-line bg-bg/90 px-4 backdrop-blur sm:mx-0 sm:px-0">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => go(t.id)}
            className={`whitespace-nowrap border-b-2 px-3 py-2.5 text-sm ${tab === t.id ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink"}`}
          >
            {t.label}
            {t.id === "flagged" && <span className="ml-1.5 rounded-full bg-surface-2 px-1.5 text-[11px] text-muted">{summary.counts.flagged_items}</span>}
          </button>
        ))}
      </div>

      <div className="py-8">
        {tab === "overview" && <Overview data={data} onOpen={(t) => go(t as TabId)} />}
        {tab === "columns" && <ColumnChecks data={data} />}
        {tab === "flagged" && <FlaggedItems caseId={summary.id} model={data.model} focus={focusItem} />}
        {tab === "time" && <OverTime data={data} />}
        {tab === "data" && (
          <RawExplorer
            caseId={summary.id}
            onOpenItem={(id) => {
              setFocusItem(id);
              go("flagged");
            }}
          />
        )}
      </div>
    </div>
  );
}
