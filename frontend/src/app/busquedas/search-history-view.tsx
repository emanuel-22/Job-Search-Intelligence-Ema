"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { type SearchRun, searchApi } from "@/lib/api/search";

import { RUN_STATUS_LABELS, formatDateTime } from "../vacantes/labels";
import { RunProgress } from "../vacantes/search-panel";

const HISTORY_LIMIT = 100;

/** Every past search with its per-source metrics, and a link to the postings it brought. */
export function SearchHistoryView() {
  const [runs, setRuns] = useState<SearchRun[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    searchApi
      .list(HISTORY_LIMIT)
      .then((found) => !cancelled && setRuns(found))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <>
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">Historial de búsquedas</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Cada búsqueda con sus resultados por fuente: cuántas vacantes trajo, cuántas ya conocías,
          errores y duración. Para buscar de nuevo, andá a{" "}
          <Link href="/vacantes" className="text-indigo-700 underline dark:text-indigo-400">
            Vacantes
          </Link>
          .
        </p>
      </header>

      {error && (
        <p role="alert" className="text-red-700 dark:text-red-400">
          No se pudo cargar el historial: {error}
        </p>
      )}
      {runs === null && !error && <p>Cargando…</p>}
      {runs?.length === 0 && (
        <p className="italic text-zinc-500">Todavía no hiciste ninguna búsqueda.</p>
      )}

      <ul className="flex flex-col gap-3">
        {runs?.map((run) => (
          <li
            key={run.id}
            className="rounded-lg border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900"
          >
            <details className="group">
              <summary className="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3">
                <span className="font-medium">{formatDateTime(run.created_at)}</span>
                <span>{RUN_STATUS_LABELS[run.status]}</span>
                {run.mode === "custom" && (
                  <span className="text-zinc-600 dark:text-zinc-400">
                    período personalizado ({formatDateTime(run.custom_from)} –{" "}
                    {formatDateTime(run.custom_to)})
                  </span>
                )}
                <span className="text-zinc-600 dark:text-zinc-400">
                  {run.totals.new_postings ?? 0} nuevas · {run.totals.updated ?? 0} actualizadas ·{" "}
                  {run.sources.length} fuente(s)
                </span>
              </summary>
              <div className="flex flex-col gap-3 border-t border-zinc-200 px-4 py-3 dark:border-zinc-800">
                <RunProgress run={run} />
                {(run.totals.new_postings ?? 0) > 0 && (
                  <Link
                    href={`/vacantes?run=${run.id}`}
                    className="self-start text-sm text-indigo-700 underline dark:text-indigo-400"
                  >
                    Ver las vacantes que trajo esta búsqueda
                  </Link>
                )}
              </div>
            </details>
          </li>
        ))}
      </ul>
    </>
  );
}
