"use client";
/**
 * /scan: upload a CSV to the optional FastAPI server (api/main.py) and show
 * the result in the same layout as the case studies.
 *
 * The static site doesn't need the API; if it isn't running, this page says
 * how to start it. The API address comes from NEXT_PUBLIC_TELLTALE_API at
 * build time (variables starting with NEXT_PUBLIC_ are baked into the
 * browser bundle), defaulting to a local server.
 */
import { useState } from "react";
import CaseView from "@/components/case/CaseView";
import { primeJson } from "@/components/case/useJson";
import type { CaseData } from "@/lib/data";

const API = process.env.NEXT_PUBLIC_TELLTALE_API ?? "http://localhost:8000";

export default function ScanForm() {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CaseData | null>(null);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!file) return;
    const form = new FormData(e.currentTarget); // picks up every named input
    setBusy(true);
    setError(null);
    try {
      const r = await fetch(`${API}/scan`, { method: "POST", body: form });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.detail ?? `${r.status} ${r.statusText}`);
      // Give this result a unique id so the tabs' fetch cache doesn't mix up runs.
      const id = `upload-${Date.now()}`;
      body.summary.id = id;
      primeJson(`/data/${id}/flagged.json`, body.flagged);
      primeJson(`/data/${id}/rows.json`, body.rows);
      setResult({ summary: body.summary, profile: body.profile, checks: body.checks, model: body.model, timeline: body.timeline });
    } catch (err) {
      setError(
        err instanceof TypeError
          ? `Couldn't reach the TELLTALE API at ${API}. Start it from the repo root with: uvicorn api.main:app`
          : String(err instanceof Error ? err.message : err),
      );
    } finally {
      setBusy(false);
    }
  }

  if (result)
    return (
      <div>
        <div className="mx-auto max-w-6xl px-4 pt-6 sm:px-6">
          <button className="text-sm text-accent hover:underline" onClick={() => setResult(null)}>← scan another file</button>
        </div>
        <CaseView data={result} />
      </div>
    );

  const field = "w-full rounded-md border border-line bg-surface px-3 py-1.5 text-sm outline-none focus:border-ink";
  return (
    <div className="mx-auto max-w-3xl px-4 pb-16 pt-12 sm:px-6">
      <p className="eyebrow">Scan your data</p>
      <h1 className="mt-2 font-display text-5xl">Upload a CSV</h1>
      <p className="mt-4 leading-relaxed text-muted">
        This page sends your file to a TELLTALE API server, which scans it and sends back the report. Nothing is stored. The server is optional
        and not part of the static site; run it yourself with <code className="font-mono text-sm">uvicorn api.main:app</code> from the repo
        root. Currently using <code className="font-mono text-sm">{API}</code>.
      </p>

      <form onSubmit={submit} className="mt-8 space-y-5 rounded-xl border border-line bg-surface p-5">
        <label className="block">
          <span className="text-sm font-medium">CSV file (up to 20 MB, 200,000 rows)</span>
          <input name="file" type="file" accept=".csv,text/csv" required onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="mt-2 block text-sm" />
        </label>
        <div className="grid gap-4 sm:grid-cols-3">
          {[
            ["group_col", "Group column", "e.g. vendor_id"],
            ["date_col", "Date column", "e.g. date"],
            ["amount_col", "Amount column", "e.g. amount"],
          ].map(([name, label, ph]) => (
            <label key={name} className="block">
              <span className="text-sm font-medium">{label}</span>
              <input name={name} placeholder={ph} className={`mt-1 ${field}`} />
            </label>
          ))}
        </div>
        <p className="-mt-2 text-xs text-faint">All optional; leave blank and TELLTALE guesses from the column names and contents.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className="text-sm font-medium">Profile</span>
            <select name="profile" className={`mt-1 ${field}`} defaultValue="generic">
              <option value="generic">Generic</option>
              <option value="payments">Payments (approval limits, vendors, bank changes)</option>
            </select>
          </label>
          <label className="block">
            <span className="text-sm font-medium">Simulations per test</span>
            <select name="reps" className={`mt-1 ${field}`} defaultValue="2000">
              <option value="1000">1,000 (fast)</option>
              <option value="2000">2,000</option>
              <option value="10000">10,000 (as in the case studies)</option>
            </select>
          </label>
        </div>
        <button disabled={!file || busy} className="rounded-md bg-ink px-4 py-2 text-sm font-medium text-bg disabled:opacity-40">
          {busy ? "Scanning…" : "Scan"}
        </button>
        {error && <p className="rounded-md bg-bad-bg px-3 py-2 text-sm text-bad">{error}</p>}
      </form>
      <p className="mt-4 text-xs text-faint">
        Results are statistical: an unusual pattern is worth reviewing, not proof of fraud or fabrication.
      </p>
    </div>
  );
}
