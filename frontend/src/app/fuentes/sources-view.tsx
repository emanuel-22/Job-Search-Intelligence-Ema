"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { ApiError } from "@/lib/api/client";
import { type Source, type SourceKind, sourcesApi } from "@/lib/api/search";

import { formatDateTime } from "../vacantes/labels";

const KIND_LABELS: Record<SourceKind, string> = {
  snapshot: "Tablero de empresa (ATS)",
  search: "Portal con búsqueda",
  feed: "Portal (feed)",
  import: "Importación manual",
};

const ADAPTER_LABELS: Record<string, string> = {
  greenhouse: "Greenhouse",
  lever: "Lever",
  ashby: "Ashby",
  getonbrd: "Get on Board",
  himalayas: "Himalayas",
  remotive: "Remotive",
};

/** Translates the backend's domain messages (English) for the known cases. */
function sourceError(e: unknown): string {
  const text = (e as Error).message;
  if (e instanceof ApiError && e.status === 409 && text.includes("already exists")) {
    return "Esa fuente ya está en la lista.";
  }
  if (e instanceof ApiError && e.status === 409 && text.includes("disable it")) {
    return "Esta fuente ya encontró vacantes: no se puede eliminar sin perder su historial. Deshabilitala.";
  }
  if (text.includes("unsupported careers URL")) {
    return "URL no soportada. Usá la página de empleos de Greenhouse, Lever o Ashby (por ejemplo jobs.lever.co/empresa).";
  }
  if (text.includes("at least one search term")) return "Ingresá al menos un término de búsqueda.";
  return `No se pudo completar la acción: ${text}`;
}

export function SourcesView() {
  const [sources, setSources] = useState<Source[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setSources((await sourcesApi.list()).filter((s) => s.kind !== "import"));
    } catch (e) {
      setError(`No se pudieron cargar las fuentes: ${(e as Error).message}`);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  async function act(action: () => Promise<unknown>, done?: string) {
    setError(null);
    setNotice(null);
    try {
      await action();
      if (done) setNotice(done);
      await load();
      return true;
    } catch (e) {
      setError(sourceError(e));
      return false;
    }
  }

  const boards = sources?.filter((s) => s.kind === "snapshot") ?? [];
  const portals = sources?.filter((s) => s.kind !== "snapshot") ?? [];

  return (
    <>
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">Fuentes</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          La lista de seguimiento que usa «Buscar nuevas oportunidades». Solo se consultan APIs
          públicas y oficiales; nunca se inicia sesión ni se envían datos personales.
        </p>
      </header>

      <AddSourceForm
        onAdd={(url, label) => act(() => sourcesApi.add(url, label), "Fuente agregada.")}
      />

      {error && (
        <p role="alert" className="text-red-700 dark:text-red-400">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="text-emerald-700 dark:text-emerald-400">
          {notice}
        </p>
      )}

      {sources && sources.length === 0 && (
        <div className="flex flex-col items-start gap-2 rounded-lg border border-dashed border-zinc-300 p-4 dark:border-zinc-700">
          <p>Todavía no hay fuentes configuradas.</p>
          <button
            type="button"
            onClick={() => void act(sourcesApi.seedExamples, "Se cargaron las fuentes de ejemplo.")}
            className="rounded-md bg-indigo-600 px-3 py-1 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Cargar fuentes de ejemplo
          </button>
          <p className="text-sm text-zinc-500">
            11 tableros de empresas verificados más Get on Board, Himalayas y Remotive con búsquedas
            de tus roles objetivo. Podés deshabilitarlas o borrarlas después.
          </p>
        </div>
      )}

      <SourceGroup title="Portales de empleo" sources={portals} act={act} />
      <SourceGroup title="Tableros de empresas" sources={boards} act={act} />

      <section aria-labelledby="credits-title" className="text-sm text-zinc-600 dark:text-zinc-400">
        <h2 id="credits-title" className="font-medium text-zinc-800 dark:text-zinc-200">
          Créditos y condiciones de uso
        </h2>
        <p>
          Los tableros importados del registro de empleadores de{" "}
          <a
            href="https://github.com/career-ops-hq/career-ops/tree/main/employers"
            className="underline"
            rel="noreferrer"
            target="_blank"
          >
            career-ops
          </a>{" "}
          (Santiago Fernández de Valderrama y colaboradores) se usan bajo licencia CC BY 4.0.
          Remotive se consulta como máximo cada 6 horas y cada aviso enlaza a su página original,
          como piden sus condiciones.
        </p>
      </section>
    </>
  );
}

function AddSourceForm({ onAdd }: { onAdd: (url: string, label?: string) => Promise<boolean> }) {
  const [url, setUrl] = useState("");
  const [label, setLabel] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (await onAdd(url.trim(), label.trim() || undefined)) {
      setUrl("");
      setLabel("");
    }
  }

  return (
    <form
      onSubmit={submit}
      aria-labelledby="add-title"
      className="flex flex-col gap-3 rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900"
    >
      <h2 id="add-title" className="text-lg font-semibold">
        Agregar una empresa
      </h2>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        Pegá la página de empleos de la empresa si usa Greenhouse, Lever o Ashby (por ejemplo{" "}
        <code>boards.greenhouse.io/empresa</code>, <code>jobs.lever.co/empresa</code> o{" "}
        <code>jobs.ashbyhq.com/empresa</code>).
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-72 flex-1 flex-col gap-1 text-sm">
          URL de la página de empleos
          <input
            type="url"
            required
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-950"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Nombre (opcional)
          <input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-950"
          />
        </label>
        <button
          type="submit"
          className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
        >
          Agregar
        </button>
      </div>
    </form>
  );
}

type Act = (action: () => Promise<unknown>, done?: string) => Promise<boolean>;

function SourceGroup({ title, sources, act }: { title: string; sources: Source[]; act: Act }) {
  if (sources.length === 0) return null;
  return (
    <section className="flex flex-col gap-2" aria-label={title}>
      <h2 className="text-lg font-semibold">{title}</h2>
      <ul className="flex flex-col gap-2">
        {sources.map((source) => (
          <SourceItem key={source.key} source={source} act={act} />
        ))}
      </ul>
    </section>
  );
}

function SourceItem({ source, act }: { source: Source; act: Act }) {
  const [editing, setEditing] = useState(false);
  const [queries, setQueries] = useState((source.config.queries ?? []).join("\n"));
  const hasQueries = Array.isArray(source.config.queries);

  async function saveQueries(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const list = queries
      .split("\n")
      .map((q) => q.trim())
      .filter(Boolean);
    if (await act(() => sourcesApi.update(source.key, { queries: list }), "Búsquedas guardadas.")) {
      setEditing(false);
    }
  }

  function remove() {
    if (window.confirm(`¿Eliminar la fuente «${source.label}»?`)) {
      void act(() => sourcesApi.remove(source.key), "Fuente eliminada.");
    }
  }

  return (
    <li className="flex flex-col gap-2 rounded-lg border border-zinc-200 bg-white px-4 py-3 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className={source.enabled ? "font-medium" : "font-medium text-zinc-400"}>
            {source.label}
          </span>{" "}
          <span className="text-sm text-zinc-500">
            · {ADAPTER_LABELS[source.adapter] ?? source.adapter} · {KIND_LABELS[source.kind]}
          </span>
        </div>
        <div className="flex gap-2 text-sm">
          <label className="flex items-center gap-1">
            <input
              type="checkbox"
              checked={source.enabled}
              onChange={(e) =>
                void act(() => sourcesApi.update(source.key, { enabled: e.target.checked }))
              }
            />
            Habilitada
          </label>
          {hasQueries && (
            <button type="button" onClick={() => setEditing(!editing)} className="underline">
              {editing ? "Cancelar" : "Editar búsquedas"}
            </button>
          )}
          <button
            type="button"
            onClick={remove}
            className="text-red-700 underline dark:text-red-400"
            aria-label={`Eliminar ${source.label}`}
          >
            Eliminar
          </button>
        </div>
      </div>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        {source.last_success_window_end
          ? `Próxima búsqueda desde ${formatDateTime(source.last_success_window_end)} (menos un margen de solapamiento).`
          : "Nunca se buscó: la primera búsqueda cubre los últimos 7 días."}
        {hasQueries && !editing && ` Búsquedas: ${(source.config.queries ?? []).join(", ")}.`}
      </p>
      {source.last_error && (
        <p className="text-sm text-amber-700 dark:text-amber-400">
          Último error ({source.consecutive_failures} seguidos): {source.last_error}
        </p>
      )}
      {source.attribution && <p className="text-xs text-zinc-500">{source.attribution}</p>}
      {editing && (
        <form onSubmit={saveQueries} className="flex flex-col gap-2">
          <label className="flex flex-col gap-1 text-sm">
            Términos de búsqueda (uno por línea)
            <textarea
              value={queries}
              onChange={(e) => setQueries(e.target.value)}
              rows={4}
              className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-950"
            />
          </label>
          <button
            type="submit"
            className="self-start rounded-md bg-indigo-600 px-3 py-1 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Guardar búsquedas
          </button>
        </form>
      )}
    </li>
  );
}
