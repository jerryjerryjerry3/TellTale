"use client";
/**
 * Raw data explorer: sortable, filterable table with flagged rows highlighted.
 *
 * Large datasets are sampled by the engine (all flagged rows + a random
 * sample), so the browser never has to hold 100,000 rows. We render at most
 * PAGE rows at a time; paging keeps scrolling smooth.
 */
import { useMemo, useState } from "react";
import { num } from "@/lib/format";
import type { RowsPayload } from "@/lib/types";
import { useJson } from "./useJson";

const PAGE = 100;

export default function RawExplorer({ caseId, onOpenItem }: { caseId: string; onOpenItem: (id: string) => void }) {
  const { data, error } = useJson<RowsPayload>(`/data/${caseId}/rows.json`);
  const [sort, setSort] = useState<{ col: number; dir: 1 | -1 } | null>(null);
  const [filter, setFilter] = useState("");
  const [onlyFlagged, setOnlyFlagged] = useState(false);
  const [page, setPage] = useState(0);

  // useMemo recomputes the filtered/sorted rows only when inputs change.
  const rows = useMemo(() => {
    if (!data) return [];
    const q = filter.trim().toLowerCase();
    let out = data.rows.map((r, i) => ({ r, id: data.row_index[i] }));
    if (onlyFlagged) out = out.filter((x) => data.flags[x.id] || data.items[x.id]);
    if (q) out = out.filter((x) => x.r.some((v) => v != null && String(v).toLowerCase().includes(q)));
    if (sort) {
      const { col, dir } = sort;
      out = [...out].sort((a, b) => {
        const va = a.r[col], vb = b.r[col];
        if (va == null) return 1;
        if (vb == null) return -1;
        return (typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb))) * dir;
      });
    }
    return out;
  }, [data, filter, onlyFlagged, sort]);

  if (error) return <p className="text-bad">Could not load data: {error}</p>;
  if (!data) return <p className="text-muted">Loading rows…</p>;
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const view = rows.slice(page * PAGE, (page + 1) * PAGE);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <input
          value={filter}
          onChange={(e) => { setFilter(e.target.value); setPage(0); }}
          placeholder="Search any value…"
          className="w-64 rounded-md border border-line bg-surface px-3 py-1.5 text-sm outline-none focus:border-ink"
        />
        <label className="flex items-center gap-2 text-sm text-muted">
          <input type="checkbox" checked={onlyFlagged} onChange={(e) => { setOnlyFlagged(e.target.checked); setPage(0); }} />
          flagged rows only
        </label>
        <span className="ml-auto text-xs text-faint">
          {num(rows.length)} rows shown
          {data.sampled && ` · sample of ${num(data.total_rows)} (every flagged row included)`}
        </span>
      </div>

      <div className="max-h-[70vh] overflow-auto rounded-xl border border-line bg-surface">
        <table className="tabular w-full text-[13px]">
          <thead className="sticky top-0 z-10 bg-surface text-left text-xs">
            <tr>
              <th className="px-3 py-2 font-normal text-faint">row</th>
              {data.columns.map((c, i) => (
                <th key={c} className="whitespace-nowrap px-3 py-2 font-medium">
                  <button
                    onClick={() => setSort(sort?.col === i ? { col: i, dir: sort.dir === 1 ? -1 : 1 } : { col: i, dir: 1 })}
                    className="hover:text-accent"
                    aria-label={`Sort by ${c}`}
                  >
                    {c} {sort?.col === i ? (sort.dir === 1 ? "▲" : "▼") : ""}
                  </button>
                </th>
              ))}
              <th className="px-3 py-2 font-normal text-faint">flags</th>
            </tr>
          </thead>
          <tbody>
            {view.map(({ r, id }) => {
              const flags = data.flags[id];
              const item = data.items[id];
              return (
                <tr key={id} className={`border-t border-line ${flags ? "bg-bad-bg/70" : item ? "bg-warn-bg/60" : ""}`}>
                  <td className="px-3 py-1.5 text-faint">{id}</td>
                  {r.map((v, j) => (
                    <td key={j} className={`whitespace-nowrap px-3 py-1.5 ${data.kinds[data.columns[j]] === "numeric" ? "text-right" : ""}`}>
                      {v == null ? <span className="text-faint">–</span> : typeof v === "number" ? num(v, Number.isInteger(v) ? 0 : 2) : String(v)}
                    </td>
                  ))}
                  <td className="whitespace-nowrap px-3 py-1.5 text-xs">
                    {flags && <span className="text-bad">{flags.join(", ")}</span>}
                    {item && (
                      <button className="ml-2 text-accent hover:underline" onClick={() => onOpenItem(item)}>
                        item {item.length > 16 ? item.slice(0, 16) + "…" : item} →
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between text-sm">
        <div className="flex gap-4 text-xs text-muted">
          <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-sm bg-bad-bg" />flagged by a check</span>
          <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-sm bg-warn-bg" />belongs to a flagged item</span>
        </div>
        <div className="flex items-center gap-2">
          <button disabled={page === 0} onClick={() => setPage(page - 1)} className="rounded border border-line px-2 py-0.5 disabled:opacity-40">←</button>
          <span className="tabular text-xs text-muted">page {page + 1} / {pages}</span>
          <button disabled={page >= pages - 1} onClick={() => setPage(page + 1)} className="rounded border border-line px-2 py-0.5 disabled:opacity-40">→</button>
        </div>
      </div>
    </div>
  );
}
