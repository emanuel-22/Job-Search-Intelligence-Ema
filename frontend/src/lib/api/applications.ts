/**
 * Typed client for the Application Tracker (`/api/v1/applications`, ADR-0020).
 * Types mirror `backend/app/modules/tracker/schemas.py`.
 */
import { apiRequest } from "./client";
import type { PostingSummary } from "./postings";

export type ApplicationStatus =
  | "new"
  | "no_application"
  | "availability_pending"
  | "applied_pending"
  | "interviewing"
  | "offer_received"
  | "rejected"
  | "discarded"
  | "closed";

export type EventKind = "change" | "note" | "correction";

export interface ApplicationEvent {
  position: number;
  kind: EventKind;
  from_status: ApplicationStatus;
  to_status: ApplicationStatus;
  note: string | null;
  occurred_at: string;
  recorded_at: string;
}

export interface Application {
  posting_id: string;
  status: ApplicationStatus;
  applied_at: string | null;
  cv_used_key: string | null;
  updated_at: string | null;
  allowed_next: ApplicationStatus[];
  events: ApplicationEvent[];
}

export interface ApplicationEventInput {
  status: ApplicationStatus;
  note?: string;
  occurred_at?: string;
  cv_key?: string;
  correction?: boolean;
}

export interface ApplicationList {
  items: { posting: PostingSummary; application: Application }[];
  counts: Partial<Record<ApplicationStatus, number>>;
}

const BASE = "/api/v1/applications";

export const applicationsApi = {
  get: (postingId: string) => apiRequest<Application>(`${BASE}/${postingId}`),
  record: (postingId: string, body: ApplicationEventInput) =>
    apiRequest<Application>(`${BASE}/${postingId}/events`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  list: (statuses: ApplicationStatus[] = []) => {
    const params = new URLSearchParams();
    statuses.forEach((s) => params.append("status", s));
    const query = params.toString();
    return apiRequest<ApplicationList>(query ? `${BASE}?${query}` : BASE);
  },
};
