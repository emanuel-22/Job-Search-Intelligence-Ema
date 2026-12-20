/** Search reports (`/api/v1/reports`): view one in the browser or save it under data/private. */
import { apiRequest } from "./client";

export interface ReportSaved {
  filename: string;
  path: string;
}

const BASE = "/api/v1/reports/searches";

export const reportsApi = {
  viewUrl: (runId: string) => `${BASE}/${runId}`,
  save: (runId: string) => apiRequest<ReportSaved>(`${BASE}/${runId}`, { method: "POST" }),
};
