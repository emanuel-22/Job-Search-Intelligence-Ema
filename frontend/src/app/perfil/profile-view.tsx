"use client";

import { type FormEvent, type ReactNode, useCallback, useEffect, useState } from "react";

import {
  ApiError,
  type Certification,
  type Preferences,
  type Profile,
  type ProfileSource,
  type Skill,
  type SourceKind,
  profileApi,
  slugify,
} from "@/lib/api/profile";

type LoadState =
  | { status: "loading" }
  | { status: "empty" }
  | { status: "error"; message: string }
  | { status: "ready"; profile: Profile };

const SKILL_CATEGORY_LABELS: Record<Skill["category"], string> = {
  technical: "Técnicas",
  tool: "Herramientas",
  methodology: "Metodologías",
  soft: "Habilidades blandas",
  domain: "Dominio",
};

const SOURCE_KIND_LABELS: Record<SourceKind, string> = {
  cv_file: "CV",
  linkedin_export: "Exportación de LinkedIn",
  website: "Sitio web",
  certificates_url: "Certificados",
  platform_profile: "Perfil en plataforma",
  other: "Otro",
};

/** Kinds that can be added as a link from the UI (files are imported through the CLI). */
const LINK_KINDS: SourceKind[] = ["website", "certificates_url", "platform_profile", "other"];

const WORK_MODE_LABELS: Record<string, string> = {
  remote: "Remoto",
  hybrid: "Híbrido",
  onsite: "Presencial",
  unknown: "",
};

const EDUCATION_STATUS_LABELS: Record<string, string> = {
  completed: "Finalizado",
  in_progress: "En curso",
  unknown: "Estado sin confirmar",
};

function period(start: string | null, end: string | null, isCurrent = false): string {
  if (!start) return end ?? "";
  return `${start} – ${isCurrent ? "actualidad" : (end ?? "?")}`;
}

function groupBy<T>(items: T[], key: (item: T) => string): [string, T[]][] {
  const groups = new Map<string, T[]>();
  for (const item of items) {
    const k = key(item);
    groups.set(k, [...(groups.get(k) ?? []), item]);
  }
  return [...groups.entries()];
}

export function ProfileView() {
  const [state, setState] = useState<LoadState>({ status: "loading" });

  const load = useCallback(async () => {
    try {
      setState({ status: "ready", profile: await profileApi.get() });
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        setState({ status: "empty" });
      } else {
        setState({ status: "error", message: (error as Error).message });
      }
    }
  }, []);

  useEffect(() => {
    // Initial fetch on mount; `load` only updates state after the request resolves.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  if (state.status === "loading") {
    return <p role="status">Cargando perfil…</p>;
  }
  if (state.status === "error") {
    return (
      <p role="alert" className="text-red-700 dark:text-red-400">
        No se pudo cargar el perfil: {state.message}
      </p>
    );
  }
  if (state.status === "empty") {
    return (
      <section className="flex flex-col gap-3">
        <h1 className="text-3xl font-semibold tracking-tight">Perfil profesional</h1>
        <p>Todavía no hay un perfil cargado. Importalo desde tu archivo privado:</p>
        <pre className="overflow-x-auto rounded-lg bg-zinc-900 p-4 text-sm text-zinc-100">
          docker compose exec backend jsi profile import data/private/profile/profile.yaml
        </pre>
      </section>
    );
  }

  const { profile } = state;
  const doc = profile.document;

  return (
    <>
      <header className="flex flex-col gap-2">
        <p className="text-sm font-medium uppercase tracking-wide text-indigo-600 dark:text-indigo-400">
          Perfil profesional · versión {profile.version}
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">{doc.basics.full_name}</h1>
        {doc.basics.headline && (
          <p className="text-lg text-zinc-700 dark:text-zinc-300">{doc.basics.headline}</p>
        )}
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          {[doc.basics.location, doc.basics.email].filter(Boolean).join(" · ")}
        </p>
        {doc.basics.summary && <p className="max-w-prose">{doc.basics.summary}</p>}
        <p className="text-xs text-zinc-500">
          Última actualización: {new Date(profile.updated_at).toLocaleString("es-AR")}. Para editar
          el contenido, modificá <code>data/private/profile/profile.yaml</code> y volvé a importarlo
          (cada cambio crea una versión nueva).
        </p>
      </header>

      {doc.review_notes.length > 0 && (
        <Section title="Pendientes de revisión" id="review">
          <ul className="list-disc space-y-1 pl-5">
            {doc.review_notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="Fuentes del perfil" id="sources">
        <SourcesPanel sources={profile.sources} onChange={load} />
      </Section>

      <Section title={`Experiencia (${doc.experience.length})`} id="experience">
        <ol className="flex flex-col gap-4">
          {doc.experience.map((item) => (
            <li key={item.key} className="flex flex-col gap-1">
              <p className="font-medium">
                {item.role} · {item.company}
              </p>
              <p className="text-sm text-zinc-600 dark:text-zinc-400">
                {[
                  period(item.start, item.end, item.is_current),
                  WORK_MODE_LABELS[item.work_mode],
                  item.location,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              {item.description && <p className="text-sm">{item.description}</p>}
              {item.skills.length > 0 && <Tags items={item.skills} />}
            </li>
          ))}
        </ol>
      </Section>

      <Section title={`Formación (${doc.education.length})`} id="education">
        <ul className="flex flex-col gap-3">
          {doc.education.map((item) => (
            <li key={item.key}>
              <p className="font-medium">{item.degree}</p>
              <p className="text-sm text-zinc-600 dark:text-zinc-400">
                {item.institution} · {period(item.start, item.end)} ·{" "}
                {EDUCATION_STATUS_LABELS[item.status]}
              </p>
            </li>
          ))}
        </ul>
      </Section>

      <Section title={`Certificaciones (${doc.certifications.length})`} id="certifications">
        <Certifications items={doc.certifications} />
      </Section>

      <Section title="Idiomas" id="languages">
        <ul className="flex flex-col gap-1">
          {doc.languages.map((language) => (
            <li key={language.name}>
              <span className="font-medium">{language.name}</span>:{" "}
              {language.level === "native"
                ? "nativo"
                : language.level === "unknown"
                  ? (language.notes ?? "sin nivel")
                  : language.level}
            </li>
          ))}
        </ul>
      </Section>

      <Section title={`Habilidades (${doc.skills.length})`} id="skills">
        <div className="flex flex-col gap-3">
          {groupBy(doc.skills, (skill) => skill.category).map(([category, skills]) => (
            <div key={category}>
              <h3 className="mb-1 text-sm font-medium text-zinc-600 dark:text-zinc-400">
                {SKILL_CATEGORY_LABELS[category as Skill["category"]]}
              </h3>
              <Tags
                items={skills.map((s) => s.name)}
                titles={skills.map((s) => `Evidencia: ${s.evidence.join(", ")}`)}
              />
            </div>
          ))}
        </div>
      </Section>

      <Section title="Preferencias de búsqueda" id="preferences">
        <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-[max-content_1fr]">
          <Pref label="Roles objetivo" value={doc.preferences.target_roles.join(", ")} />
          <Pref label="Seniority" value={doc.preferences.seniority.join(", ")} />
          <Pref
            label="Modalidad"
            value={doc.preferences.work_modes.map((m) => WORK_MODE_LABELS[m]).join(", ")}
          />
          <Pref label="Ubicaciones" value={doc.preferences.allowed_locations.join(", ")} />
          <Pref label="Salario mínimo" value={minimumSalaries(doc.preferences)} />
          <Pref label="Objetivo profesional" value={doc.preferences.north_star ?? ""} />
        </dl>
      </Section>

      <Section title={`CVs base (${profile.cv_documents.length})`} id="cvs">
        <ul className="grid gap-2 sm:grid-cols-2">
          {profile.cv_documents.map((cv) => (
            <li
              key={cv.key}
              className="rounded-md border border-zinc-200 px-3 py-2 dark:border-zinc-800"
            >
              <p className="font-medium">
                {cv.label}{" "}
                <span className="text-xs font-normal uppercase text-zinc-500">{cv.language}</span>
              </p>
              <Tags items={cv.focus_tags} />
            </li>
          ))}
        </ul>
      </Section>
    </>
  );
}

function Section({ title, id, children }: { title: string; id: string; children: ReactNode }) {
  return (
    <section
      aria-labelledby={`${id}-title`}
      className="rounded-lg border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900"
    >
      <h2 id={`${id}-title`} className="mb-3 text-xl font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}

function Tags({ items, titles }: { items: string[]; titles?: string[] }) {
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Etiquetas">
      {items.map((item, index) => (
        <li
          key={item}
          title={titles?.[index]}
          className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
        >
          {item}
        </li>
      ))}
    </ul>
  );
}

function Pref({ label, value }: { label: string; value: string }) {
  return (
    <>
      <dt className="font-medium">{label}</dt>
      <dd className={value ? "" : "italic text-zinc-500"}>{value || "Sin definir"}</dd>
    </>
  );
}

function Certifications({ items }: { items: Certification[] }) {
  return (
    <div className="flex flex-col gap-4">
      {groupBy(items, (c) => c.category ?? "otras").map(([category, certs]) => (
        <details key={category} className="group">
          <summary className="cursor-pointer font-medium">
            {category} ({certs.length})
          </summary>
          <ul className="mt-2 flex flex-col gap-1 pl-4 text-sm">
            {certs.map((cert) => (
              <li key={cert.key}>
                {cert.credential_url ? (
                  <a
                    href={cert.credential_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-indigo-700 underline dark:text-indigo-400"
                  >
                    {cert.name}
                  </a>
                ) : (
                  cert.name
                )}{" "}
                <span className="text-zinc-500">
                  · {cert.issuer}
                  {cert.issued ? ` · ${cert.issued}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}

function SourcesPanel({
  sources,
  onChange,
}: {
  sources: ProfileSource[];
  onChange: () => Promise<void>;
}) {
  const [error, setError] = useState<string | null>(null);
  const links = sources.filter((s) => s.url);
  const files = sources.filter((s) => s.file_path);

  async function remove(source: ProfileSource) {
    if (!window.confirm(`¿Quitar la fuente «${source.label}»?`)) return;
    setError(null);
    try {
      await profileApi.deleteSource(source.key);
      await onChange();
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 409
          ? `No se puede quitar «${source.label}»: hay datos del perfil que la citan como fuente.`
          : (e as Error).message,
      );
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h3 className="mb-2 font-medium">Enlaces ({links.length})</h3>
        <ul className="flex flex-col gap-2">
          {links.map((source) => (
            <li key={source.key} className="flex flex-wrap items-center justify-between gap-2">
              <span>
                <span className="font-medium">{source.label}</span>{" "}
                <span className="text-xs text-zinc-500">({SOURCE_KIND_LABELS[source.kind]})</span>
                <br />
                <a
                  href={source.url ?? undefined}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="break-all text-sm text-indigo-700 underline dark:text-indigo-400"
                >
                  {source.url}
                </a>
                {source.notes && (
                  <span className="block text-xs text-zinc-500">{source.notes}</span>
                )}
              </span>
              <button
                type="button"
                onClick={() => void remove(source)}
                className="rounded-md border border-zinc-300 px-2 py-1 text-sm hover:bg-zinc-100 focus-visible:outline-2 dark:border-zinc-700 dark:hover:bg-zinc-800"
                aria-label={`Quitar ${source.label}`}
              >
                Quitar
              </button>
            </li>
          ))}
        </ul>
        {error && (
          <p role="alert" className="mt-2 text-sm text-red-700 dark:text-red-400">
            {error}
          </p>
        )}
      </div>

      <AddLinkForm onAdded={onChange} />

      <details>
        <summary className="cursor-pointer font-medium">Archivos ({files.length})</summary>
        <ul className="mt-2 flex flex-col gap-1 pl-4 text-sm">
          {files.map((source) => (
            <li key={source.key}>
              {source.label} <span className="text-zinc-500">· {source.file_path}</span>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-zinc-500">
          Los archivos (CVs, exportación de LinkedIn) se guardan en{" "}
          <code>data/private/profile/</code> y se registran al importar el YAML.
        </p>
      </details>
    </div>
  );
}

function AddLinkForm({ onAdded }: { onAdded: () => Promise<void> }) {
  const [label, setLabel] = useState("");
  const [url, setUrl] = useState("");
  const [kind, setKind] = useState<SourceKind>("website");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const key = slugify(label);
    if (!key) {
      setError("El nombre debe tener al menos una letra o número.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await profileApi.addSource({ key, kind, label, url, notes: notes || undefined });
      setLabel("");
      setUrl("");
      setNotes("");
      await onAdded();
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 409
          ? "Ya existe una fuente con ese nombre."
          : (e as Error).message,
      );
    } finally {
      setSaving(false);
    }
  }

  const inputClass =
    "rounded-md border border-zinc-300 bg-white px-2 py-1.5 dark:border-zinc-700 dark:bg-zinc-950";

  return (
    <form
      onSubmit={(e) => void submit(e)}
      className="flex flex-col gap-3 rounded-md bg-zinc-50 p-4 dark:bg-zinc-950"
      aria-labelledby="add-link-title"
    >
      <h3 id="add-link-title" className="font-medium">
        Agregar enlace
      </h3>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-sm">
          Nombre
          <input
            required
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            className={inputClass}
            placeholder="Perfil de GitHub"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Tipo
          <select
            value={kind}
            onChange={(e) => setKind(e.target.value as SourceKind)}
            className={inputClass}
          >
            {LINK_KINDS.map((k) => (
              <option key={k} value={k}>
                {SOURCE_KIND_LABELS[k]}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm sm:col-span-2">
          URL
          <input
            required
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            className={inputClass}
            placeholder="https://…"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm sm:col-span-2">
          Notas (opcional)
          <input value={notes} onChange={(e) => setNotes(e.target.value)} className={inputClass} />
        </label>
      </div>
      {error && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={saving}
        className="self-start rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
      >
        {saving ? "Guardando…" : "Agregar"}
      </button>
      <p className="text-xs text-zinc-500">
        Guardar un enlace sólo lo registra como fuente: el sistema no entra a la página ni usa tu
        sesión. Su contenido se incorpora al perfil cuando lo revisás y lo agregás al YAML.
      </p>
    </form>
  );
}

function minimumSalaries(prefs: Preferences): string {
  const period = (p: string | null) =>
    p === "yearly" ? " anual" : p === "monthly" ? " mensual" : "";
  const amount = (value: string) => Number(value).toLocaleString("es-AR");
  const main = prefs.min_salary
    ? [`${prefs.salary_currency ?? ""} ${amount(prefs.min_salary)}${period(prefs.salary_period)}`]
    : [];
  const alternatives = (prefs.alternative_min_salaries ?? []).map(
    (s) => `${s.currency} ${amount(s.amount)}${period(s.period)}`,
  );
  return [...main, ...alternatives].map((s) => s.trim()).join(" o ");
}
