/** Spanish UI labels for discovery values (kept apart so components stay readable). */
import type { ApplicationStatus, EventKind } from "@/lib/api/applications";
import type { DateConfidence, IngestResult, PostingView, WorkMode } from "@/lib/api/postings";
import type { Confidence, Priority, Recommendation, Verdict } from "@/lib/api/matching";
import type { PriorityFilter } from "@/lib/api/opportunities";
import type { RunSource, RunSourceStatus, RunStatus } from "@/lib/api/search";

export const VIEW_LABELS: Record<PostingView, string> = {
  active: "Vacantes",
  unverified: "Fecha no verificada",
  discarded: "Descartadas",
};

export const APPLICATION_STATUS_LABELS: Record<ApplicationStatus, string> = {
  new: "Nueva",
  no_application: "Sin postulación registrada",
  availability_pending: "Falta confirmar disponibilidad",
  applied_pending: "Postulada/Pendiente",
  interviewing: "En entrevista",
  offer_received: "Oferta recibida",
  rejected: "Rechazada",
  discarded: "Descartada por mí",
  closed: "Vacante cerrada",
};

export const EVENT_KIND_LABELS: Record<EventKind, string> = {
  change: "Cambio",
  note: "Nota",
  correction: "Corrección",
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
  filter_work_mode: "modalidad fuera de tus preferencias",
  filter_location: "ubicación fuera de tus preferencias",
  filter_salary: "salario publicado debajo de tu mínimo",
  filter_excluded_company: "empresa excluida",
  filter_excluded_keyword: "palabra excluida",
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

export function formatDateTime(value: string | null): string {
  return value
    ? new Date(value).toLocaleString("es-AR", { dateStyle: "short", timeStyle: "short" })
    : "";
}

export const RUN_STATUS_LABELS: Record<RunStatus, string> = {
  queued: "En cola",
  running: "Buscando…",
  succeeded: "Búsqueda completada",
  partial: "Completada con errores en algunas fuentes",
  failed: "La búsqueda falló",
  interrupted: "Interrumpida",
};

export const RUN_SOURCE_STATUS_LABELS: Record<RunSourceStatus, string> = {
  pending: "Pendiente",
  running: "Buscando…",
  succeeded: "Lista",
  failed: "Falló",
  skipped: "Omitida",
};

/** Explains why a source was skipped or failed. Technical errors are shown as they come. */
export function sourceNote(s: Pick<RunSource, "status" | "error">): string {
  const error = s.error ?? "";
  if (s.status === "skipped") {
    if (error.includes("disabled")) return "Omitida: la fuente está deshabilitada.";
    const hours = error.match(/less than ([\d.]+) h/);
    if (hours) {
      return `Omitida: se consultó hace menos de ${hours[1]} h (límite de uso de la fuente).`;
    }
    if (error === "interrupted") return "Omitida: la búsqueda se interrumpió.";
    return `Omitida: ${error}`;
  }
  if (error === "interrupted") return "Interrumpida antes de terminar.";
  return `Error: ${error} (se reintentará el mismo período en la próxima búsqueda).`;
}

// --- matching ---
export const PRIORITY_LABELS: Record<Priority, string> = {
  high: "Prioridad alta",
  medium: "Prioridad media",
  low: "Prioridad baja",
  excluded: "Excluida",
};

export const PRIORITY_STYLES: Record<Priority, string> = {
  high: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200",
  medium: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200",
  low: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
  excluded: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-200",
};

export const PRIORITY_FILTER_LABELS: Record<PriorityFilter, string> = {
  high: "Alta",
  medium: "Media",
  low: "Baja",
  excluded: "Excluida",
  unscored: "Sin evaluar",
};

export const APPLY_CHANNEL_LABELS: Record<string, string> = {
  external_url: "Enlace externo",
  email: "Correo electrónico",
  platform: "En la plataforma de la fuente",
  unknown: "Sin informar",
};

export const RECOMMENDATION_LABELS: Record<Recommendation, string> = {
  apply: "Postularte",
  consider: "Evaluarla con más detalle",
  skip: "No priorizarla",
};

export const CONFIDENCE_LEVEL_LABELS: Record<Confidence, string> = {
  high: "alta",
  medium: "media",
  low: "baja",
};

export const VERDICT_LABELS: Record<Verdict, string> = {
  met: "Cumple",
  partial: "En parte",
  unmet: "No cumple",
  unknown: "Sin información",
};

export const VERDICT_STYLES: Record<Verdict, string> = {
  met: "text-emerald-800 dark:text-emerald-300",
  partial: "text-amber-800 dark:text-amber-300",
  unmet: "text-red-800 dark:text-red-300",
  unknown: "text-zinc-600 dark:text-zinc-400",
};

export const CATEGORY_LABELS: Record<string, string> = {
  skill: "Habilidad",
  experience: "Experiencia",
  language: "Idioma",
  education: "Formación",
  other: "Otro",
};

export function extractorLabel(extractor: string): string {
  if (extractor === "rules") return "motor de reglas";
  const tool = extractor.replace("assisted:", "");
  const names: Record<string, string> = { claude: "Claude", chatgpt: "ChatGPT", gemini: "Gemini" };
  return `asistente (${names[tool] ?? tool})`;
}

/** Backend messages are in English (API contract); show the known ones in Spanish. */
const MATCHING_ERRORS: [string, string][] = [
  ["a profile is required", "Cargá tu perfil en «Perfil» para poder evaluar vacantes."],
  ["there are no postings to export", "No hay vacantes evaluadas para armar el paquete."],
  [
    "the profile changed since the package was exported",
    "Tu perfil cambió desde que generaste el paquete: generalo de nuevo.",
  ],
  ["does not contain a JSON object", "La respuesta no contiene un objeto JSON."],
  ["invalid assistant response", "La respuesta del asistente no cumple el formato esperado"],
  ["unsupported package_version", "La respuesta corresponde a otra versión del paquete."],
];

export function matchingErrorMessage(error: unknown): string {
  const text = error instanceof Error ? error.message : String(error);
  const known = MATCHING_ERRORS.find(([needle]) => text.includes(needle));
  if (!known) return text;
  const detail = text.split(": ").slice(1).join(": ");
  return known[0] === "invalid assistant response" && detail ? `${known[1]}: ${detail}` : known[1];
}
