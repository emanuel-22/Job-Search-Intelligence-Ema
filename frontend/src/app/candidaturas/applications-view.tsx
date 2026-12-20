"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import {
  type ApplicationList,
  type ApplicationStatus,
  applicationsApi,
} from "@/lib/api/applications";

import { ApplicationPanel } from "../vacantes/application-panel";
import { APPLICATION_STATUS_LABELS, WORK_MODE_LABELS, formatDate } from "../vacantes/labels";
import { APPLICATION_STATUSES } from "../vacantes/url-state";

const RECORDED = APPLICATION_STATUSES.filter((s) => s !== "new");

/** Every posting with something recorded, most recently changed first, filterable by status. */
export function ApplicationsView() {
  const [status, setStatus] = useState<ApplicationStatus | null>(null);
  const [data, setData] = useState<ApplicationList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await applicationsApi.list(status ? [status] : []));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [status]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  const total = RECORDED.reduce((sum, s) => sum + (data?.counts[s] ?? 0), 0);

  return (
    <>
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">Candidaturas</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Las vacantes en las que registraste algo: postulaciones, entrevistas, descartes y notas.
          Para registrar una nueva, abrí la vacante en{" "}
          <Link href="/vacantes" className="text-indigo-700 underline dark:text-indigo-400">
            Vacantes
          </Link>
          . La app solo lleva el registro: nunca se postula ni escribe por vos.
        </p>
      </header>

      <div role="group" aria-label="Filtrar por estado" className="flex flex-wrap gap-2 text-sm">
        <StatusButton pressed={status === null} onClick={() => setStatus(null)}>
          Todas ({total})
        </StatusButton>
        {RECORDED.map((s) => (
          <StatusButton key={s} pressed={status === s} onClick={() => setStatus(s)}>
            {APPLICATION_STATUS_LABELS[s]} ({data?.counts[s] ?? 0})
          </StatusButton>
        ))}
      </div>

      {error && (
        <p role="alert" className="text-red-700 dark:text-red-400">
          No se pudieron cargar las candidaturas: {error}
        </p>
      )}
      {data === null && !error && <p>Cargando…</p>}
      {data?.items.length === 0 && (
        <p className="italic text-zinc-500">
          {status
            ? "No hay candidaturas con este estado."
            : "Todavía no registraste ninguna candidatura."}
        </p>
      )}

      <ul className="flex flex-col gap-2">
        {data?.items.map(({ posting, application }) => {
          const open = openId === posting.id;
          return (
            <li
              key={posting.id}
              className="rounded-lg border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900"
            >
              <button
                type="button"
                aria-expanded={open}
                onClick={() => setOpenId(open ? null : posting.id)}
                className="flex w-full flex-col gap-1 px-4 py-3 text-left"
              >
                <span className="font-medium">
                  {posting.title}
                  {posting.company && (
                    <span className="font-normal text-zinc-600 dark:text-zinc-400">
                      {" "}
                      · {posting.company}
                    </span>
                  )}
                </span>
                <span className="flex flex-wrap gap-x-3 text-sm text-zinc-600 dark:text-zinc-400">
                  <span className="rounded-full bg-sky-50 px-2 text-sky-900 dark:bg-sky-950 dark:text-sky-200">
                    {APPLICATION_STATUS_LABELS[application.status]}
                  </span>
                  <span>{WORK_MODE_LABELS[posting.work_mode]}</span>
                  {application.applied_at && (
                    <span>Postulada el {formatDate(application.applied_at)}</span>
                  )}
                  <span>Último cambio: {formatDate(application.updated_at)}</span>
                  {posting.status !== "open" && <span>La vacante ya no está abierta</span>}
                </span>
              </button>
              {open && (
                <div className="flex flex-col gap-3 border-t border-zinc-200 px-4 py-3 text-sm dark:border-zinc-800">
                  {posting.canonical_url && (
                    <a
                      href={posting.canonical_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="self-start text-indigo-700 underline dark:text-indigo-400"
                    >
                      Ver la publicación original
                      <span className="sr-only"> (se abre en una pestaña nueva)</span>
                    </a>
                  )}
                  <ApplicationPanel postingId={posting.id} onChanged={load} />
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </>
  );
}

function StatusButton({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={
        pressed
          ? "rounded-full bg-indigo-600 px-3 py-1 font-medium text-white"
          : "rounded-full bg-zinc-100 px-3 py-1 font-medium text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-300"
      }
    >
      {children}
    </button>
  );
}
