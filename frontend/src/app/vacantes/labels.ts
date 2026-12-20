/** Spanish UI labels for discovery values (kept apart so components stay readable). */
import type { DateConfidence, IngestResult, PostingView, WorkMode } from "@/lib/api/postings";

export const VIEW_LABELS: Record<PostingView, string> = {
  active: "Vacantes",
  unverified: "Fecha no verificada",
  discarded: "Descartadas",
};

export const WORK_MODE_LABELS: Record<WorkMode, string> = {
  remote: "Remoto",
  hybrid: "Híbrido",
  onsite: "Presencial",
  unknown: "Modalidad sin informar",
};

export const CONFIDENCE_LABELS: Record<DateConfidence, string> = {
  confirmed: "Fecha confirmada",
  estimated: "Fecha estimada",
  unknown: "Sin fecha",
};

export const DISCARD_LABELS: Record<string, string> = {
  duplicate: "duplicada",
  closed: "la búsqueda está cerrada",
  invalid_link: "enlace inválido",
  not_a_job: "no parece una vacante",
  manual: "descartada por vos",
};

export const CHANGE_LABELS: Record<string, string> = {
  new: "Nueva",
  updated: "Actualizada",
  unchanged: "Sin cambios",
  reposted: "Republicada",
};

export function outcomeMessage(result: IngestResult): string {
  switch (result.outcome) {
    case "new":
      return `Vacante nueva registrada: «${result.title}».`;
    case "updated":
      return `Ya existía «${result.title}»: se actualizó con los datos nuevos.`;
    case "unchanged":
      return `Ya existía «${result.title}»: se registró como duplicada, sin cambios.`;
    case "reposted":
      return `Ya existía «${result.title}»: se registró como republicada.`;
    case "discarded":
      return `«${result.title}» se guardó como descartada (${
        DISCARD_LABELS[result.discard_reason ?? ""] ?? result.discard_reason
      }). Si fue un error, restaurala desde «Descartadas».`;
  }
}

export function formatDate(value: string | null): string {
  return value ? new Date(value).toLocaleDateString("es-AR") : "";
}

export function formatSalary(p: {
  salary_min: string | null;
  salary_max: string | null;
  salary_currency: string | null;
  salary_period: string | null;
}): string | null {
  if (!p.salary_min) return null;
  const n = (v: string) => Number(v).toLocaleString("es-AR");
  const range = p.salary_max ? `${n(p.salary_min)} – ${n(p.salary_max)}` : n(p.salary_min);
  const period =
    p.salary_period === "monthly" ? " / mes" : p.salary_period === "yearly" ? " / año" : "";
  return `${p.salary_currency ?? ""} ${range}${period}`.trim();
}
