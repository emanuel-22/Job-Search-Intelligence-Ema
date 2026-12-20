import { apiRequest } from "./client";

export { ApiError } from "./client";

/**
 * Typed client for the profile API. Types mirror `backend/app/modules/profile/schemas.py`
 * (hand-written for now; generating them from OpenAPI is planned once the API grows).
 */

export type WorkMode = "remote" | "hybrid" | "onsite" | "unknown";
export type SourceKind =
  "cv_file" | "linkedin_export" | "website" | "certificates_url" | "platform_profile" | "other";

export interface Basics {
  full_name: string;
  headline: string | null;
  summary: string | null;
  location: string | null;
  email: string | null;
  phone: string | null;
  website_url: string | null;
  linkedin_url: string | null;
}

export interface Experience {
  key: string;
  company: string;
  role: string;
  location: string | null;
  work_mode: WorkMode;
  start: string;
  end: string | null;
  is_current: boolean;
  description: string | null;
  achievements: string[];
  skills: string[];
  source_keys: string[];
}

export interface Education {
  key: string;
  institution: string;
  degree: string;
  field: string | null;
  status: "completed" | "in_progress" | "unknown";
  start: string | null;
  end: string | null;
  notes: string | null;
  source_keys: string[];
}

export interface Certification {
  key: string;
  name: string;
  issuer: string;
  platform: string | null;
  category: string | null;
  issued: string | null;
  credential_url: string | null;
  source_keys: string[];
}

export interface Language {
  name: string;
  level: string;
  notes: string | null;
}

export interface Skill {
  name: string;
  category: "technical" | "tool" | "methodology" | "soft" | "domain";
  level: number | null;
  evidence: string[];
}

export interface SalaryAmount {
  amount: string;
  currency: string;
  period: "monthly" | "yearly";
}

export interface Preferences {
  target_roles: string[];
  seniority: string[];
  work_modes: WorkMode[];
  allowed_locations: string[];
  relocation: boolean | null;
  min_salary: string | null;
  target_salary: string | null;
  salary_currency: string | null;
  salary_period: "monthly" | "yearly" | null;
  /** Minimums in other currencies, compared without exchange rates. */
  alternative_min_salaries: SalaryAmount[];
  excluded_companies: string[];
  excluded_keywords: string[];
  north_star: string | null;
}

export interface ProfileDocument {
  schema_version: 1;
  basics: Basics;
  experience: Experience[];
  education: Education[];
  certifications: Certification[];
  languages: Language[];
  skills: Skill[];
  preferences: Preferences;
  review_notes: string[];
}

export interface ProfileSource {
  key: string;
  kind: SourceKind;
  label: string;
  url: string | null;
  file_path: string | null;
  notes: string | null;
  last_imported_at?: string | null;
}

export interface CVDocument {
  key: string;
  label: string;
  file_path: string;
  language: "es" | "en";
  focus_tags: string[];
}

export interface Profile {
  version: number;
  updated_at: string;
  document: ProfileDocument;
  sources: ProfileSource[];
  cv_documents: CVDocument[];
}

export interface NewLinkSource {
  key: string;
  kind: SourceKind;
  label: string;
  url: string;
  notes?: string;
}

const BASE = "/api/v1/profile";
const request = <T>(path: string, init?: RequestInit) => apiRequest<T>(`${BASE}${path}`, init);

export const profileApi = {
  get: () => request<Profile>(""),
  addSource: (source: NewLinkSource) =>
    request<ProfileSource>("/sources", { method: "POST", body: JSON.stringify(source) }),
  deleteSource: (key: string) =>
    request<void>(`/sources/${encodeURIComponent(key)}`, { method: "DELETE" }),
};

/** "Perfil de GitHub" -> "perfil-de-github" (matches the backend key pattern). */
export function slugify(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 64);
}
