/**
 * Typed client for the dashboard read API (`/api/v1/opportunities`, ADR-0019).
 * Types mirror `backend/app/modules/dashboard/schemas.py`.
 */
import type { ApplicationStatus } from "./applications";
import { apiRequest } from "./client";
import type { Priority, Score } from "./matching";
import type { PostingSummary, PostingView, WorkMode } from "./postings";
import type { RunStatus } from "./search";

export type SortOrder = "recent" | "fit";
/** "unscored": not evaluated yet. */
export type PriorityFilter = Priority | "unscored";

export interface OpportunityFilters {
  q?: string;
  work_mode?: WorkMode[];
  priority?: PriorityFilter[];
  min_score?: number;
  source?: string;
  run?: string;
  application?: ApplicationStatus[];
}

export interface OpportunityQuery extends OpportunityFilters {
  view: PostingView;
  sort: SortOrder;
  limit: number;
  offset: number;
}

export interface Opportunity {
  posting: PostingSummary;
  evaluation: Score | null;
  application_status: ApplicationStatus;
}

export interface OpportunityList {
  items: Opportunity[];
  total: number;
  counts: Record<PostingView, number>;
  limit: number;
  offset: number;
}

export interface LastRun {
  id: string;
  status: RunStatus;
  created_at: string;
  finished_at: string | null;
  new_postings: number;
  open_by_priority: Partial<Record<PriorityFilter, number>>;
}

export interface DashboardSummary {
  last_run: LastRun | null;
  open_by_priority: Partial<Record<PriorityFilter, number>>;
  open_total: number;
}

/** Repeated keys for lists (`work_mode=remote&work_mode=hybrid`), as FastAPI expects. */
export function opportunityParams(query: OpportunityQuery): URLSearchParams {
  const params = filterParams(query);
  params.set("limit", String(query.limit));
  params.set("offset", String(query.offset));
  return params;
}

/** The tab, order and filters, without paging (the CSV export takes every page). */
export function filterParams(
  query: OpportunityFilters & { view: PostingView; sort: SortOrder },
): URLSearchParams {
  const params = new URLSearchParams({ view: query.view, sort: query.sort });
  if (query.q) params.set("q", query.q);
  query.work_mode?.forEach((m) => params.append("work_mode", m));
  query.priority?.forEach((p) => params.append("priority", p));
  if (query.min_score !== undefined) params.set("min_score", String(query.min_score));
  if (query.source) params.set("source", query.source);
  if (query.run) params.set("run", query.run);
  query.application?.forEach((a) => params.append("application", a));
  return params;
}

const BASE = "/api/v1/opportunities";

export const opportunitiesApi = {
  list: (query: OpportunityQuery) =>
    apiRequest<OpportunityList>(`${BASE}?${opportunityParams(query)}`),
  summary: () => apiRequest<DashboardSummary>(`${BASE}/summary`),
  /** A plain link (not fetch): the browser downloads the file itself. */
  exportUrl: (query: OpportunityFilters & { view: PostingView; sort: SortOrder }) =>
    `${BASE}/export.csv?${filterParams(query)}`,
};
