/**
 * Typed client for the postings API. Types mirror `backend/app/modules/discovery/schemas.py`.
 */
import { apiRequest } from "./client";
import type { WorkMode } from "./profile";

export type { WorkMode };
export type DateConfidence = "confirmed" | "estimated" | "unknown";
export type PostingView = "active" | "unverified" | "discarded";
export type IngestOutcome = "new" | "updated" | "unchanged" | "reposted" | "discarded";

export interface ManualImport {
  text?: string;
  html?: string;
  url?: string;
  title?: string;
  company?: string;
  location?: string;
  work_mode?: WorkMode;
  posted_on?: string; // YYYY-MM-DD
  origin?: string;
}

export interface IngestResult {
  posting_id: string;
  outcome: IngestOutcome;
  matched_by: string | null;
  discard_reason: string | null;
  title: string;
}

export interface PostingSummary {
  id: string;
  title: string;
  company: string | null;
  location: string | null;
  work_mode: WorkMode;
  seniority: string | null;
  posted_at: string | null;
  reposted_at: string | null;
  first_discovered_at: string;
  date_confidence: DateConfidence;
  status: "open" | "closed" | "discarded";
  source_key: string;
  canonical_url: string | null;
  salary_min: string | null;
  salary_max: string | null;
  salary_currency: string | null;
  salary_period: string | null;
  discard_reason: string | null;
}

export interface Sighting {
  id: string;
  source_key: string;
  source_label: string;
  source_url: string | null;
  seen_at: string;
  change: "new" | "updated" | "unchanged" | "reposted";
  matched_by: string | null;
}

export interface Discard {
  id: string;
  reason: string;
  detail: string | null;
  rule_ref: string | null;
  discarded_at: string;
  reverted_at: string | null;
}

export interface PostingDetail extends PostingSummary {
  description: string;
  employment_type: string | null;
  apply_channel: string;
  apply_url: string | null;
  apply_email: string | null;
  source_updated_at: string | null;
  last_seen_at: string;
  closed_at: string | null;
  date_source: string;
  link_status: string;
  sightings: Sighting[];
  discards: Discard[];
}

export interface PostingList {
  items: PostingSummary[];
  total: number;
  counts: Record<PostingView, number>;
}

const BASE = "/api/v1/postings";
const post = <T>(path: string, body?: unknown) =>
  apiRequest<T>(`${BASE}${path}`, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });

export const postingsApi = {
  list: (view: PostingView, q?: string) => {
    const params = new URLSearchParams({ view });
    if (q) params.set("q", q);
    return apiRequest<PostingList>(`${BASE}?${params}`);
  },
  get: (id: string) => apiRequest<PostingDetail>(`${BASE}/${id}`),
  import: (data: ManualImport) => post<IngestResult>("/import", data),
  importBatch: (items: ManualImport[]) => post<IngestResult[]>("/import-batch", { items }),
  discard: (id: string, detail?: string) => post<PostingDetail>(`/${id}/discard`, { detail }),
  restore: (id: string) => post<PostingDetail>(`/${id}/restore`),
};

/** Drop empty strings so optional fields are omitted instead of sent as "". */
export function compact(data: ManualImport): ManualImport {
  return Object.fromEntries(
    Object.entries(data).filter(([, value]) => typeof value === "string" && value.trim() !== ""),
  ) as ManualImport;
}
