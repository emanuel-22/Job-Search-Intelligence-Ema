/**
 * Typed client for on-demand search and the watchlist of sources.
 * Types mirror `backend/app/modules/discovery/schemas.py`.
 */
import { apiRequest } from "./client";

export type RunMode = "incremental" | "custom";
export type RunStatus = "queued" | "running" | "succeeded" | "partial" | "failed" | "interrupted";
export type RunSourceStatus = "pending" | "running" | "succeeded" | "failed" | "skipped";
export type SourceKind = "snapshot" | "search" | "feed" | "import";

export interface RunSource {
  source_key: string;
  label: string;
  adapter: string;
  attribution: string | null;
  status: RunSourceStatus;
  window_start: string;
  window_end: string;
  started_at: string | null;
  finished_at: string | null;
  fetched: number;
  out_of_window: number;
  new_postings: number;
  updated: number;
  reposted: number;
  duplicates: number;
  discarded: number;
  unconfirmed_date: number;
  closed: number;
  errors: number;
  api_calls: number;
  duration_ms: number | null;
  error: string | null;
}

export interface SearchRun {
  id: string;
  trigger: string;
  mode: RunMode;
  status: RunStatus;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  heartbeat_at: string | null;
  custom_from: string | null;
  custom_to: string | null;
  totals: Record<string, number>;
  error_summary: string | null;
  sources: RunSource[];
}

export interface StartSearch {
  mode?: RunMode;
  sources?: string[];
  date_from?: string; // YYYY-MM-DD
  date_to?: string;
}

export interface Source {
  key: string;
  label: string;
  kind: SourceKind;
  adapter: string;
  enabled: boolean;
  config: { board?: string; queries?: string[]; [key: string]: unknown };
  attribution: string | null;
  last_success_window_end: string | null;
  last_success_at: string | null;
  last_attempt_at: string | null;
  consecutive_failures: number;
  last_error: string | null;
}

export interface SourceUpdate {
  enabled?: boolean;
  label?: string;
  queries?: string[];
}

export const ACTIVE_STATUSES: RunStatus[] = ["queued", "running"];

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

export const searchApi = {
  start: (data: StartSearch) => apiRequest<SearchRun>("/api/v1/search-runs", json("POST", data)),
  get: (id: string) => apiRequest<SearchRun>(`/api/v1/search-runs/${id}`),
  list: (limit = 10) => apiRequest<SearchRun[]>(`/api/v1/search-runs?limit=${limit}`),
};

export const sourcesApi = {
  list: () => apiRequest<Source[]>("/api/v1/sources"),
  add: (careers_url: string, label?: string) =>
    apiRequest<Source>("/api/v1/sources", json("POST", { careers_url, label: label || undefined })),
  seedExamples: () => apiRequest<Source[]>("/api/v1/sources/seed-examples", json("POST")),
  update: (key: string, data: SourceUpdate) =>
    apiRequest<Source>(`/api/v1/sources/${encodeURIComponent(key)}`, json("PATCH", data)),
  remove: (key: string) =>
    apiRequest<void>(`/api/v1/sources/${encodeURIComponent(key)}`, json("DELETE")),
};
