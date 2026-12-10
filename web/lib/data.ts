/**
 * Read the engine's JSON files at BUILD time.
 *
 * Server components (the default in Next.js's app/ folder) run on the build
 * machine, so they can use Node's `fs` to read files directly. The finished
 * pages contain the data, and no request is made when a visitor opens them.
 *
 * Only small files are read here. Big ones (flagged.json, rows.json) are
 * fetched in the browser when their tab is opened, so pages load fast.
 */
import fs from "node:fs";
import path from "node:path";
import type { CaseIndexEntry, CheckResult, ModelInfo, Profile, Summary, Timeline, Validation } from "./types";

const DATA = path.join(process.cwd(), "public", "data");

function read<T>(...parts: string[]): T {
  return JSON.parse(fs.readFileSync(path.join(DATA, ...parts), "utf8")) as T;
}

export function getCases(): CaseIndexEntry[] {
  return read<CaseIndexEntry[]>("index.json");
}

export function getValidation(): Validation | null {
  try {
    return read<Validation>("validation.json");
  } catch {
    return null; // the site still builds before validate.py has been run
  }
}

export function getCase(id: string) {
  return {
    summary: read<Summary>(id, "summary.json"),
    profile: read<Profile>(id, "profile.json"),
    checks: read<CheckResult[]>(id, "checks.json"),
    model: read<ModelInfo | null>(id, "model.json"),
    timeline: read<Timeline | null>(id, "timeline.json"),
  };
}

export type CaseData = ReturnType<typeof getCase>;
