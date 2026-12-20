/**
 * Typed client for the matching API. Types mirror `backend/app/modules/matching/schemas.py`.
 */
import { apiRequest } from "./client";

export type Verdict = "met" | "partial" | "unmet" | "unknown";
export type Priority = "high" | "medium" | "low" | "excluded";
export type Recommendation = "apply" | "consider" | "skip";
export type Confidence = "high" | "medium" | "low";
export type RequirementCategory = "skill" | "experience" | "language" | "education" | "other";
export type AssistedTool = "claude" | "chatgpt" | "gemini" | "other";

export interface EvaluateSummary {
  candidates: number;
  evaluated: number;
  current: number;
  excluded: number;
  discarded: number;
  restored: number;
  kept_by_user: number;
  profile_version: number;
}

export interface Score {
  posting_id: string;
  status: "completed" | "excluded";
  score: number | null;
  priority: Priority;
  recommendation: Recommendation;
  confidence: Confidence;
  extractor: string;
  current: boolean;
}

export interface RequirementResult {
  position: number;
  text: string;
  kind: "must" | "nice";
  category: RequirementCategory;
  skill: string | null;
  quote: string | null;
  verdict: Verdict;
  evidence: { key: string; label: string }[];
  note: string | null;
  implicit: boolean;
  degraded: boolean;
}

export interface Evaluation extends Omit<Score, "current"> {
  base_score: number | null;
  role_family: string | null;
  role_label: string | null;
  recommended_cv: { key: string; label: string } | null;
  cv_reason: string | null;
  rationale: string;
  posting_language: string;
  sections_found: boolean;
  exclusions: { reason: string; detail: string }[];
  adjustments: { key: string; label: string; points: number }[];
  transferable: string[];
  gaps: string[];
  requirements: RequirementResult[];
  evaluated_at: string;
  profile_version: number;
  scoring_version: number;
  current: boolean;
}

export interface AssistedPackage {
  package_version: string;
  profile_version: number;
  posting_ids: string[];
  prompt: string;
}

export interface AssistedImportResult {
  imported: Score[];
  degraded: number;
  rejected: { posting_id: string | null; error: string }[];
}

const BASE = "/api/v1/matching";
const post = <T>(path: string, body: unknown) =>
  apiRequest<T>(`${BASE}${path}`, { method: "POST", body: JSON.stringify(body) });

export const matchingApi = {
  evaluate: (force = false) => post<EvaluateSummary>("/evaluate", { force }),
  get: (postingId: string) => apiRequest<Evaluation | null>(`${BASE}/postings/${postingId}`),
  scores: (ids: string[]) => {
    if (ids.length === 0) return Promise.resolve([] as Score[]);
    const params = new URLSearchParams();
    ids.forEach((id) => params.append("ids", id));
    return apiRequest<Score[]>(`${BASE}/scores?${params}`);
  },
  exportPackage: (limit: number) => post<AssistedPackage>("/assisted/export", { limit }),
  importResponse: (tool: AssistedTool, response: string) =>
    post<AssistedImportResult>("/assisted/import", { tool, response }),
};
