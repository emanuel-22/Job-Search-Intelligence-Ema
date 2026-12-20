"use client";

import type { DashboardSummary, PriorityFilter } from "@/lib/api/opportunities";

import { PRIORITY_FILTER_LABELS, RUN_STATUS_LABELS, formatDateTime } from "./labels";

const SHOWN: PriorityFilter[] = ["high", "medium", "low", "unscored"];

/**
 * "How am I doing" at a glance: open postings by priority and what the last search brought.
 * Every number is a button that applies the matching filter to the list below.
 */
export function SummaryCard({
  summary,
  onPriority,
  onRun,
}: {
  summary: DashboardSummary | null;
  onPriority: (priority: PriorityFilter) => void;
  onRun: (runId: string) => void;
}) {
  if (!summary) return null;
  const run = summary.last_run;
  const runHigh = run?.open_by_priority.high ?? 0;
  const runOpen = run ? Object.values(run.open_by_priority).reduce((a, b) => a + (b ?? 0), 0) : 0;

  return (
    <section
      aria-labelledby="summary-title"
      className="grid gap-4 rounded-lg border border-zinc-200 bg-white p-4 text-sm sm:grid-cols-2 dark:border-zinc-800 dark:bg-zinc-900"
    >
      <div className="flex flex-col gap-2">
        <h2 id="summary-title" className="font-semibold">
          Vacantes abiertas: {summary.open_total}
        </h2>
        <ul className="flex flex-wrap gap-2">
          {SHOWN.map((priority) => (
            <li key={priority}>
              <button
                type="button"
                onClick={() => onPriority(priority)}
                className="rounded-md border border-zinc-300 px-2 py-1 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
              >
                {PRIORITY_FILTER_LABELS[priority]}:{" "}
                <strong>{summary.open_by_priority[priority] ?? 0}</strong>
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div className="flex flex-col gap-2">
        <h2 className="font-semibold">Última búsqueda</h2>
        {run ? (
          <>
            <p className="text-zinc-600 dark:text-zinc-400">
              {formatDateTime(run.finished_at ?? run.created_at)} · {RUN_STATUS_LABELS[run.status]}
            </p>
            <p>
              Trajo <strong>{run.new_postings}</strong> vacante(s) nueva(s)
              {runOpen > 0 && (
                <>
                  ; siguen abiertas {runOpen}, {runHigh} con prioridad alta
                </>
              )}
              .
            </p>
            {runOpen > 0 && (
              <button
                type="button"
                onClick={() => onRun(run.id)}
                className="self-start text-indigo-700 underline dark:text-indigo-400"
              >
                Ver las vacantes de esa búsqueda
              </button>
            )}
          </>
        ) : (
          <p className="text-zinc-600 dark:text-zinc-400">Todavía no hiciste ninguna búsqueda.</p>
        )}
      </div>
    </section>
  );
}
