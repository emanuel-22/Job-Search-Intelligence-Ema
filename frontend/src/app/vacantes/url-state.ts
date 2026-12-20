/**
 * The list state (tab, filters, order, page) lives in the URL query string, so a reload,
 * the back button or a bookmark keeps it. These two pure functions translate between the
 * URL and the state; anything unknown or invalid in the URL falls back to the default.
 */
import type { ApplicationStatus } from "@/lib/api/applications";
import type { PriorityFilter, SortOrder } from "@/lib/api/opportunities";
import type { PostingView, WorkMode } from "@/lib/api/postings";

export const PAGE_SIZE = 25;

export interface ListState {
  view: PostingView;
  sort: SortOrder;
  page: number; // 1-based
  q: string;
  work_mode: WorkMode[];
  priority: PriorityFilter[];
  min_score: number | null;
  source: string;
  run: string;
  application: ApplicationStatus[];
}

export const DEFAULT_STATE: ListState = {
  view: "active",
  sort: "recent",
  page: 1,
  q: "",
  work_mode: [],
  priority: [],
  min_score: null,
  source: "",
  run: "",
  application: [],
};

const VIEWS: readonly PostingView[] = ["active", "unverified", "discarded"];
const SORTS: readonly SortOrder[] = ["recent", "fit"];
export const WORK_MODES: readonly WorkMode[] = ["remote", "hybrid", "onsite", "unknown"];
export const PRIORITIES: readonly PriorityFilter[] = [
  "high",
  "medium",
  "low",
  "excluded",
  "unscored",
];

export const APPLICATION_STATUSES: readonly ApplicationStatus[] = [
  "new",
  "no_application",
  "availability_pending",
  "applied_pending",
  "interviewing",
  "offer_received",
  "rejected",
  "discarded",
  "closed",
];

function oneOf<T extends string>(value: string | null, allowed: readonly T[], fallback: T): T {
  return allowed.includes(value as T) ? (value as T) : fallback;
}

function allOf<T extends string>(values: string[], allowed: readonly T[]): T[] {
  return allowed.filter((v) => values.includes(v)); // stable order, no duplicates
}

export function parseListState(params: URLSearchParams): ListState {
  const page = Number(params.get("page"));
  const minScore = params.get("min_score");
  const score = minScore === null ? NaN : Number(minScore);
  return {
    view: oneOf(params.get("view"), VIEWS, DEFAULT_STATE.view),
    sort: oneOf(params.get("sort"), SORTS, DEFAULT_STATE.sort),
    page: Number.isInteger(page) && page > 0 ? page : 1,
    q: params.get("q")?.trim() ?? "",
    work_mode: allOf(params.getAll("work_mode"), WORK_MODES),
    priority: allOf(params.getAll("priority"), PRIORITIES),
    min_score: Number.isInteger(score) && score >= 0 && score <= 100 ? score : null,
    source: params.get("source") ?? "",
    run: params.get("run") ?? "",
    application: allOf(params.getAll("application"), APPLICATION_STATUSES),
  };
}

/** Only non-default values are written, so a clean list has a clean URL (`/vacantes`). */
export function serializeListState(state: ListState): string {
  const params = new URLSearchParams();
  if (state.view !== DEFAULT_STATE.view) params.set("view", state.view);
  if (state.q) params.set("q", state.q);
  state.work_mode.forEach((m) => params.append("work_mode", m));
  state.priority.forEach((p) => params.append("priority", p));
  if (state.min_score !== null) params.set("min_score", String(state.min_score));
  if (state.source) params.set("source", state.source);
  if (state.run) params.set("run", state.run);
  state.application.forEach((a) => params.append("application", a));
  if (state.sort !== DEFAULT_STATE.sort) params.set("sort", state.sort);
  if (state.page > 1) params.set("page", String(state.page));
  return params.toString();
}

/** How many filters (beyond the tab and the order) are narrowing the list. */
export function activeFilterCount(state: ListState): number {
  return (
    (state.q ? 1 : 0) +
    state.work_mode.length +
    state.priority.length +
    (state.min_score !== null ? 1 : 0) +
    (state.source ? 1 : 0) +
    (state.run ? 1 : 0) +
    state.application.length
  );
}
