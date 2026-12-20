"use client";

import { type FormEvent, useEffect, useState } from "react";

import type { PriorityFilter } from "@/lib/api/opportunities";
import type { WorkMode } from "@/lib/api/postings";
import { type Source, sourcesApi } from "@/lib/api/search";

import { APPLICATION_STATUS_LABELS, PRIORITY_FILTER_LABELS, WORK_MODE_LABELS } from "./labels";
import {
  APPLICATION_STATUSES,
  type ListState,
  PRIORITIES,
  WORK_MODES,
  activeFilterCount,
} from "./url-state";

const MIN_SCORES = [50, 60, 70, 80, 90];
const MANUAL_SOURCE = { key: "manual", label: "Importación manual" };

type Patch = Partial<Omit<ListState, "view" | "sort" | "page">>;

/**
 * Filters for the list. Checkboxes and selects apply at once; the text search applies on
 * submit (Enter or "Buscar") so every keystroke does not trigger a request.
 */
export function FiltersBar({
  state,
  runLabel,
  onChange,
  onClear,
}: {
  state: ListState;
  runLabel: string | null;
  onChange: (patch: Patch) => void;
  onClear: () => void;
}) {
  const [query, setQuery] = useState(state.q);
  const [sources, setSources] = useState<Pick<Source, "key" | "label">[]>([MANUAL_SOURCE]);

  // Keep the box in sync when the URL changes from outside (back button, "Limpiar").
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => setQuery(state.q), [state.q]);

  useEffect(() => {
    let cancelled = false;
    sourcesApi
      .list()
      .then((found) => {
        if (cancelled) return;
        const known = found.map(({ key, label }) => ({ key, label }));
        setSources([...known.filter((s) => s.key !== MANUAL_SOURCE.key), MANUAL_SOURCE]);
      })
      .catch(() => undefined); // the filter still works with the manual source only
    return () => {
      cancelled = true;
    };
  }, []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onChange({ q: query.trim() });
  }

  function toggle<T extends string>(list: T[], value: T): T[] {
    return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
  }

  const count = activeFilterCount(state);

  return (
    <section
      aria-label="Filtros"
      className="flex flex-col gap-3 rounded-lg border border-zinc-200 p-4 text-sm dark:border-zinc-800"
    >
      <form onSubmit={submit} role="search" className="flex flex-wrap items-end gap-2">
        <div className="flex flex-1 flex-col gap-1">
          <label htmlFor="posting-search" className="font-medium">
            Buscar por puesto o empresa
          </label>
          <input
            id="posting-search"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ej.: analista funcional"
            className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-950"
          />
        </div>
        <button
          type="submit"
          className="rounded-md border border-zinc-300 px-3 py-1 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
        >
          Buscar
        </button>
      </form>

      <div className="flex flex-wrap gap-x-8 gap-y-3">
        <fieldset className="flex flex-col gap-1">
          <legend className="mb-1 font-medium">Modalidad</legend>
          <div className="flex flex-wrap gap-x-3 gap-y-1">
            {WORK_MODES.map((mode: WorkMode) => (
              <label key={mode} className="flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={state.work_mode.includes(mode)}
                  onChange={() => onChange({ work_mode: toggle(state.work_mode, mode) })}
                />
                {mode === "unknown" ? "Sin informar" : WORK_MODE_LABELS[mode]}
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="flex flex-col gap-1">
          <legend className="mb-1 font-medium">Prioridad</legend>
          <div className="flex flex-wrap gap-x-3 gap-y-1">
            {PRIORITIES.map((priority: PriorityFilter) => (
              <label key={priority} className="flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={state.priority.includes(priority)}
                  onChange={() => onChange({ priority: toggle(state.priority, priority) })}
                />
                {PRIORITY_FILTER_LABELS[priority]}
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="flex flex-col gap-1">
          <legend className="mb-1 font-medium">Candidatura</legend>
          <div className="flex flex-wrap gap-x-3 gap-y-1">
            {APPLICATION_STATUSES.map((status) => (
              <label key={status} className="flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={state.application.includes(status)}
                  onChange={() => onChange({ application: toggle(state.application, status) })}
                />
                {APPLICATION_STATUS_LABELS[status]}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="flex flex-col gap-1">
          <label htmlFor="min-score" className="font-medium">
            Compatibilidad mínima
          </label>
          <select
            id="min-score"
            value={state.min_score ?? ""}
            onChange={(e) =>
              onChange({ min_score: e.target.value === "" ? null : Number(e.target.value) })
            }
            className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-950"
          >
            <option value="">Cualquiera</option>
            {MIN_SCORES.map((value) => (
              <option key={value} value={value}>
                {value} o más
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor="source-filter" className="font-medium">
            Fuente
          </label>
          <select
            id="source-filter"
            value={state.source}
            onChange={(e) => onChange({ source: e.target.value })}
            className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-950"
          >
            <option value="">Todas</option>
            {sources.map((s) => (
              <option key={s.key} value={s.key}>
                {s.label}
              </option>
            ))}
            {state.source && !sources.some((s) => s.key === state.source) && (
              <option value={state.source}>{state.source}</option>
            )}
          </select>
        </div>
      </div>

      {(count > 0 || runLabel) && (
        <div className="flex flex-wrap items-center gap-3">
          {runLabel && (
            <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-indigo-900 dark:bg-indigo-950 dark:text-indigo-200">
              {runLabel}{" "}
              <button
                type="button"
                onClick={() => onChange({ run: "" })}
                className="ml-1 underline"
                aria-label="Quitar el filtro de búsqueda"
              >
                quitar
              </button>
            </span>
          )}
          <button
            type="button"
            onClick={onClear}
            className="text-indigo-700 underline dark:text-indigo-400"
          >
            Limpiar filtros ({count})
          </button>
        </div>
      )}
    </section>
  );
}
