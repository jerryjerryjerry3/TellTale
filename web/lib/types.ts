/**
 * TypeScript types for the JSON files the Python engine writes.
 *
 * Why types? TypeScript checks at build time that we only read fields that
 * exist (e.g. `summary.n_rows`, not `summary.rows`). If engine/export.py
 * changes a field name, `npm run typecheck` points at every place to fix.
 * These mirror engine/export.py and engine/checks/base.py.
 */

export type Level = "consistent" | "worth_a_look" | "strongly_unusual";

export interface CaseIndexEntry {
  id: string;
  name: string;
  description: string;
  synthetic: boolean;
  n_rows: number;
  n_cols: number;
  n_groups: number | null;
  row_label: string;
  rating: Level;
  rating_text: string;
  counts: Counts;
  source: string | null;
}

export interface Counts {
  checks_ran: number;
  checks_skipped: number;
  strongly_unusual: number;
  worth_a_look: number;
  flagged_items: number;
  model_flagged: number;
  flagged_rows: number;
}

export interface Summary extends CaseIndexEntry {
  options: Record<string, unknown>;
  resolved: { amount: string | null; date: string | null; group: string | null; bank: string | null; approver: string | null };
  column_ratings: Record<string, Level>;
  top_findings: { check: string; title: string; column: string | null; level: Level; finding: string }[];
  summary: string;
  disclaimer: string;
  generated_at: string;
}

export interface HistogramData {
  edges: number[];
  counts: number[];
}

export interface ColumnProfile {
  name: string;
  kind: "numeric" | "categorical" | "datetime" | "id";
  n: number;
  n_missing: number;
  pct_missing: number;
  n_unique: number;
  examples: string[];
  summary: Record<string, unknown>;
  cleaning: string[];
  histogram?: { linear: HistogramData; log?: HistogramData; clipped: boolean } | null;
}

export interface Profile {
  n_rows: number;
  n_cols: number;
  columns: ColumnProfile[];
}

/** The simulated null distribution behind a p-value (the "probability view"). */
export interface NullDist {
  bin_edges: number[];
  counts: number[];
  observed: number;
  reps: number;
  mean: number;
  sd: number;
  p_value: number;
}

/** Chart payloads: `type` says which chart component draws it. */
export type ChartData =
  | { type: "digits"; labels: string[]; observed: number[]; expected: number[]; ci_low: number[]; ci_high: number[]; null: NullDist }
  | { type: "rate_vs_null"; observed: number; expected: number; null: NullDist }
  | { type: "timeline"; periods: string[]; counts: number[]; metric: number[]; metric_label: string; share_0_or_5: number[] | null; split_scores: (number | null)[]; change_period: string; null: NullDist }
  | { type: "heatmap"; rows: string[]; cols: number[]; values: number[][] | null; by_day: number[]; bursts?: { start: string; count: number; typical: number }[] }
  | { type: "limit_bands"; limits: { limit: number; under?: number; below?: number; over?: number; p_value?: number; skipped?: string }[] }
  | { type: "scatter"; x_label: string; y_label: string; points: { group: string; x: number; y: number; new: boolean; flagged: boolean }[] }
  | { type: "events"; events: { group: string; change_date: string; large_payments: number; max_ratio: number; reverted: boolean }[] }
  | { type: "top_values"; values: { value: number; count: number; share: number }[] }
  | { type: "pairs"; pairs: { original: number; duplicate: number; days_apart: number }[] }
  | { type: "rule_examples"; rules: { rule: string; holds: number; examples: { row: number; expected: number; actual: number }[] }[] };

export interface CheckResult {
  check_id: string;
  title: string;
  column: string | null;
  status: "ran" | "skipped";
  skip_reason: string | null;
  p_value: number | null;
  q_value: number | null;
  score: number;
  level: Level;
  statistics: Record<string, unknown>;
  finding: string;
  caption: string;
  chart: ChartData | null;
  flagged_rows: number[];
  n_flagged_rows: number;
  flagged_groups: { group: string; reason: string; [k: string]: unknown }[];
}

export interface Reason {
  feature: string;
  label: string;
  z: number;
  value: number;
  typical: number;
  text: string;
}

export interface FeatureValue {
  name: string;
  label: string;
  unit: string;
  value: number;
  typical: number;
  low: number;
  high: number;
  z: number;
  direction: number;
}

export interface FlaggedItem {
  id: string;
  label: string;
  kind: "group" | "row";
  n_rows: number;
  anomaly_score: number;
  score_percentile: number;
  flagged_by_model: boolean;
  priority: number;
  rank: number;
  checks: { check: string; title: string; level: Level; text: string }[];
  reasons: Reason[];
  features: FeatureValue[];
  row_ids: number[];
  benford?: { labels: string[]; observed: number[]; expected: number[]; n: number } | null;
  total?: number;
}

export interface ModelInfo {
  mode: "group" | "row";
  key: string | null;
  n_items: number;
  n_flagged: number;
  threshold: number;
  contamination: number;
  histogram: HistogramData;
  features: { name: string; label: string; direction: number }[];
  caption: string;
}

export interface Timeline {
  freq: "M" | "W" | "D";
  periods: string[];
  counts: number[];
  amount_sum?: number[];
  change_points: { column: string; period: string; date: string; level: Level; p_value: number; tvd: number }[];
}

export interface RowsPayload {
  columns: string[];
  kinds: Record<string, ColumnProfile["kind"]>;
  row_index: number[];
  rows: (string | number | boolean | null)[][];
  flags: Record<string, string[]>;
  items: Record<string, string>;
  total_rows: number;
  sampled: boolean;
}

export interface Stat {
  mean: number | null;
  min: number | null;
  max: number | null;
  n: number;
}

export interface Validation {
  seeds: number[];
  generated_at: string;
  headline: Record<"profile" | "checks" | "tests" | "model" | "explanations" | "report", { metric: string; value: number; format: string; support: string }>;
  checks: { check: string; column: string | null; unit: string; target: string; target_label: string; precision: Stat; recall: Stat; detected_rate: number }[];
  planted: { kind: string; label: string; found_rate: number; top10_rate: number; model_rate: number; median_rank: number | null; ranks: (number | null)[]; reason_match_rate: number }[];
  confusion: { tp: number; fp: number; fn: number; tn: number };
  final: { precision: number; recall: number };
  precision_at_5: Stat;
  clean: { checks_ran: number; false_alarms: number; false_alarm_rate: number; raw_p_below_001: number; tests_with_p: number; alarms_by_check: Record<string, number> };
  change_point: { exact_month_rate: number; within_1_month_rate: number; per_seed: { seed: number; true: string; found: string | null; months_off: number | null; p_value: number }[] };
  sales_model_top500_precision: Stat;
  profile_accuracy: number;
}
