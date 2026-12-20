/**
 * Typed client for Career Intelligence (`/api/v1/intelligence`, ADR-0021).
 * Types mirror `backend/app/modules/intelligence/schemas.py`.
 */
import { apiRequest } from "./client";
import type { WorkMode } from "./postings";

export type Scope = "open" | "all";
export type RequirementCategory = "skill" | "experience" | "language" | "education" | "other";

export interface SkillDemand {
  skill: string;
  postings: number;
  share: number;
  must: number;
  met: number;
  partial: number;
  unmet: number;
  unknown: number;
}

export interface Gap {
  label: string;
  category: RequirementCategory;
  postings: number;
  must: number;
}

export interface RoleFit {
  role_family: string | null;
  label: string;
  postings: number;
  avg_score: number | null;
  max_score: number | null;
  high: number;
}

export interface WorkModeFit {
  work_mode: WorkMode;
  postings: number;
  share: number;
  avg_score: number | null;
  high: number;
}

export interface Intelligence {
  scope: Scope;
  analyzed: number;
  excluded: number;
  unscored: number;
  profile_versions: number[];
  skills: SkillDemand[];
  gaps: Gap[];
  to_improve: Gap[];
  roles: RoleFit[];
  work_modes: WorkModeFit[];
}

export const intelligenceApi = {
  get: (scope: Scope = "open", limit = 15) =>
    apiRequest<Intelligence>(`/api/v1/intelligence?scope=${scope}&limit=${limit}`),
};
