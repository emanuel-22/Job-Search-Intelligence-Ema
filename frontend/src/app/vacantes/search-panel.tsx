"use client";

import Link from "next/link";
import { type FormEvent, useCallback, useEffect, useState } from "react";

import { ApiError } from "@/lib/api/client";
import {
  ACTIVE_STATUSES,
  type RunSource,
  type SearchRun,
  type StartSearch,
  searchApi,
} from "@/lib/api/search";

import { RUN_SOURCE_STATUS_LABELS, RUN_STATUS_LABELS, formatDateTime, sourceNote } from "./labels";

export const POLL_MS = 2000;

const isActive = (run: SearchRun | null) => !!run && ACTIVE_STATUSES.includes(run.status);

const formatSeconds = (ms: number) =>
  `${(ms / 1000).toLocaleString("es-AR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`;

const NO_SOURCES = "No hay fuentes habilitadas.";

/** The API speaks English (code language); the UI explains known cases in Spanish. */
function startErrorMessage(e: Error): string {
  const text = e.message;
  if (text.includes("no enabled sources")) return `${NO_SOURCES} Agregá o habilitá alguna.`;
  if (text.includes("in the future")) return "El período no puede empezar en el futuro.";
  if (text.includes("cannot exceed")) return "El período no puede superar los 90 días.";
  if (text.includes("must not be after")) return "La fecha «Desde» debe ser anterior a «Hasta».";
  return `No se pudo iniciar la búsqueda: ${text}`;
}

/**
 * "Buscar nuevas oportunidades": starts an on-demand search, polls its progress per source and
 * shows the recent history. The search runs in the backend; closing the page does not stop it.
 */
export function SearchPanel({ onFinished }: { onFinished: () => void | Promise<void> }) {
  const [current, setCurrent] = useState<SearchRun | null>(null);
  const [history, setHistory] = useState<SearchRun[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");

  const loadHistory = useCallback(async () => {
    try {
      const runs = await searchApi.list(5);
      setHistory(runs);
      return runs;
    } catch (e) {
      setError(`No se pudo cargar el historial de búsquedas: ${(e as Error).message}`);
      return [];
    }
  }, []);

  useEffect(() => {
    // On mount, resume following a search that is still running.
    let cancelled = false;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadHistory().then((runs) => {
      if (!cancelled && runs[0] && isActive(runs[0])) setCurrent(runs[0]);
    });
    return () => {
      cancelled = true;
    };
  }, [loadHistory]);

  useEffect(() => {
    if (!current || !isActive(current)) return;
    const timer = setTimeout(async () => {
      try {
        const run = await searchApi.get(current.id);
        setCurrent(run);
        if (!isActive(run)) {
          await loadHistory();
          await onFinished();
        }
      } catch (e) {
        setError(`No se pudo consultar el progreso: ${(e as Error).message}`);
      }
    }, POLL_MS);
    return () => clearTimeout(timer);
  }, [current, loadHistory, onFinished]);

  async function start(data: StartSearch) {
    setStarting(true);
    setError(null);
    try {
      setCurrent(await searchApi.start(data));
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        // Another search is running (maybe from another tab or the CLI): follow it instead.
        const runs = await loadHistory();
        const active = runs.find(isActive);
        if (active) setCurrent(active);
        setError("Ya hay una búsqueda en curso: se muestra su progreso.");
      } else {
        setError(startErrorMessage(e as Error));
      }
    } finally {
      setStarting(false);
    }
  }

  function startCustom(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void start({ mode: "custom", date_from: from, date_to: to });
  }

  const busy = starting || isActive(current);

  return (
    <section
      aria-labelledby="search-title"
      className="flex flex-col gap-4 rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="search-title" className="text-lg font-semibold">
            Búsqueda en fuentes
          </h2>
          <p className="text-sm text-zinc-600 dark:text-zinc-400">
            Cada fuente busca desde su última búsqueda exitosa (la primera vez, los últimos 7 días).
            Configurá las fuentes en{" "}
            <Link href="/fuentes" className="underline">
              Fuentes
            </Link>
            .
          </p>
        </div>
        <button
          type="button"
          onClick={() => void start({})}
          disabled={busy}
          className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {busy ? "Buscando…" : "Buscar nuevas oportunidades"}
        </button>
      </div>

      <details className="text-sm">
        <summary className="cursor-pointer text-zinc-700 dark:text-zinc-300">
          Buscar en un período personalizado
        </summary>
        <form onSubmit={startCustom} className="mt-3 flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1">
            Desde
            <input
              type="date"
              required
              value={from}
              onChange={(e) => setFrom(e.target.value)}
              className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-950"
            />
          </label>
          <label className="flex flex-col gap-1">
            Hasta
            <input
              type="date"
              required
              value={to}
              min={from || undefined}
              onChange={(e) => setTo(e.target.value)}
              className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-950"
            />
          </label>
          <button
            type="submit"
            disabled={busy}
            className="rounded-md border border-zinc-300 px-3 py-1 disabled:opacity-50 dark:border-zinc-700"
          >
            Buscar en este período
          </button>
          <p className="basis-full text-zinc-500">
            No modifica el punto de partida de las búsquedas normales.
          </p>
        </form>
      </details>

      {error && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {error}
          {error.startsWith(NO_SOURCES) ? (
            <>
              {" "}
              <Link href="/fuentes" className="underline">
                Ir a Fuentes
              </Link>
            </>
          ) : null}
        </p>
      )}

      {current && <RunProgress run={current} />}

      {history.length > 0 && (
        <div className="flex flex-col gap-1">
          <h3 className="text-sm font-medium">Búsquedas recientes</h3>
          <ul className="flex flex-col gap-1 text-sm text-zinc-600 dark:text-zinc-400">
            {history.map((run) => (
              <li key={run.id}>
                <button
                  type="button"
                  onClick={() => setCurrent(run)}
                  className="text-left hover:underline"
                >
                  {formatDateTime(run.created_at)} · {RUN_STATUS_LABELS[run.status]}
                  {run.mode === "custom" && " · período personalizado"}
                  {run.totals.new_postings !== undefined &&
                    ` · ${run.totals.new_postings} nuevas, ${run.totals.updated ?? 0} actualizadas`}
                </button>
              </li>
            ))}
          </ul>
          <Link
            href="/busquedas"
            className="self-start text-sm text-indigo-700 underline dark:text-indigo-400"
          >
            Ver el historial completo
          </Link>
        </div>
      )}
    </section>
  );
}

export function RunProgress({ run }: { run: SearchRun }) {
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm font-medium" aria-live="polite">
        {RUN_STATUS_LABELS[run.status]}
        {run.finished_at && ` · terminó ${formatDateTime(run.finished_at)}`}
        {run.totals.new_postings !== undefined && ` · ${run.totals.new_postings} nuevas en total`}
      </p>
      {run.error_summary && (
        <p className="text-sm text-amber-700 dark:text-amber-400">{run.error_summary}</p>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Progreso por fuente</caption>
          <thead className="text-zinc-500">
            <tr>
              <th scope="col" className="py-1 pr-3 font-medium">
                Fuente
              </th>
              <th scope="col" className="py-1 pr-3 font-medium">
                Estado
              </th>
              <th scope="col" className="py-1 pr-3 font-medium">
                Nuevas
              </th>
              <th scope="col" className="py-1 pr-3 font-medium">
                Actualizadas
              </th>
              <th scope="col" className="py-1 pr-3 font-medium">
                Ya conocidas
              </th>
              <th scope="col" className="py-1 pr-3 font-medium">
                Descartadas
              </th>
              <th scope="col" className="py-1 pr-3 font-medium">
                Cerradas
              </th>
              <th scope="col" className="py-1 pr-3 font-medium">
                Sin fecha
              </th>
              <th scope="col" className="py-1 pr-3 font-medium">
                Errores
              </th>
              <th scope="col" className="py-1 font-medium">
                Duración
              </th>
            </tr>
          </thead>
          <tbody>
            {run.sources.map((s) => (
              <SourceRow key={s.source_key} source={s} />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function SourceRow({ source: s }: { source: RunSource }) {
  return (
    <>
      <tr className="border-t border-zinc-100 dark:border-zinc-800">
        <th scope="row" className="py-1 pr-3 font-normal">
          {s.label}
        </th>
        <td className="py-1 pr-3">{RUN_SOURCE_STATUS_LABELS[s.status]}</td>
        <td className="py-1 pr-3">{s.new_postings + s.reposted}</td>
        <td className="py-1 pr-3">{s.updated}</td>
        <td className="py-1 pr-3">{s.duplicates}</td>
        <td className="py-1 pr-3">{s.discarded}</td>
        <td className="py-1 pr-3">{s.closed}</td>
        <td className="py-1 pr-3">{s.unconfirmed_date}</td>
        <td className="py-1 pr-3">{s.errors}</td>
        <td className="py-1">{s.duration_ms !== null ? formatSeconds(s.duration_ms) : "—"}</td>
      </tr>
      {s.error && (
        <tr>
          <td colSpan={10} className="pb-1 text-xs text-zinc-500">
            {sourceNote(s)}
          </td>
        </tr>
      )}
    </>
  );
}
