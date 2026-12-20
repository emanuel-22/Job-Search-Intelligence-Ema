"use client";

import { type FormEvent, useEffect, useId, useState } from "react";

import { type Application, type ApplicationStatus, applicationsApi } from "@/lib/api/applications";
import { type CVDocument, profileApi } from "@/lib/api/profile";

import { APPLICATION_STATUS_LABELS, EVENT_KIND_LABELS, formatDate } from "./labels";
import { APPLICATION_STATUSES } from "./url-state";

/** Today as `YYYY-MM-DD` in the browser's timezone (the `max` of the date input). */
function today(): string {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
}

/**
 * My candidacy for one posting: current status, a form to record what I did, and the history.
 * It only records: the app never applies, sends CVs or writes to anyone.
 */
export function ApplicationPanel({
  postingId,
  onChanged,
}: {
  postingId: string;
  onChanged?: (application: Application) => void | Promise<void>;
}) {
  const ids = useId();
  const [application, setApplication] = useState<Application | null>(null);
  const [cvs, setCvs] = useState<CVDocument[]>([]);
  const [target, setTarget] = useState<ApplicationStatus | "">("");
  const [correction, setCorrection] = useState(false);
  const [date, setDate] = useState("");
  const [cvKey, setCvKey] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    applicationsApi
      .get(postingId)
      .then((a) => !cancelled && setApplication(a))
      .catch((e: Error) => !cancelled && setError(e.message));
    profileApi
      .get()
      .then((p) => !cancelled && setCvs(p.cv_documents))
      .catch(() => undefined); // without a profile the CV selector is simply hidden
    return () => {
      cancelled = true;
    };
  }, [postingId]);

  if (!application) {
    return error ? (
      <p role="alert" className="text-red-700 dark:text-red-400">
        No se pudo cargar la candidatura: {error}
      </p>
    ) : (
      <p>Cargando candidatura…</p>
    );
  }

  const current = application.status;
  // A correction may go anywhere (except "new"); normally only the allowed moves.
  const options = correction
    ? APPLICATION_STATUSES.filter((s) => s !== "new" && s !== current)
    : application.allowed_next;
  const keepsStatus = target === current;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!target) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const saved = await applicationsApi.record(postingId, {
        status: target,
        note: note.trim() || undefined,
        // Noon local time: the chosen day stays the same in any timezone conversion.
        occurred_at: date ? new Date(`${date}T12:00:00`).toISOString() : undefined,
        cv_key: target === "applied_pending" && cvKey ? cvKey : undefined,
        correction: correction && !keepsStatus,
      });
      setApplication(saved);
      setMessage(
        keepsStatus
          ? "Nota agregada al historial."
          : `Estado actualizado: ${APPLICATION_STATUS_LABELS[saved.status]}.`,
      );
      setTarget("");
      setCorrection(false);
      setDate("");
      setCvKey("");
      setNote("");
      await onChanged?.(saved);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  const cvLabel = cvs.find((c) => c.key === application.cv_used_key)?.label;

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md bg-zinc-50 p-3 dark:bg-zinc-950"
    >
      <h3 id={`${ids}-title`} className="font-semibold">
        Candidatura: <span className="font-normal">{APPLICATION_STATUS_LABELS[current]}</span>
      </h3>
      {(application.applied_at || application.cv_used_key) && (
        <p className="text-zinc-600 dark:text-zinc-400">
          {application.applied_at && `Postulada el ${formatDate(application.applied_at)}`}
          {application.applied_at && application.cv_used_key && " · "}
          {application.cv_used_key && `CV usado: ${cvLabel ?? application.cv_used_key}`}
        </p>
      )}

      <form onSubmit={submit} className="flex flex-col gap-2">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor={`${ids}-status`} className="font-medium">
              Registrar
            </label>
            <select
              id={`${ids}-status`}
              value={target}
              onChange={(e) => setTarget(e.target.value as ApplicationStatus | "")}
              className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-900"
            >
              <option value="">Elegí un estado…</option>
              {options.map((s) => (
                <option key={s} value={s}>
                  {APPLICATION_STATUS_LABELS[s]}
                </option>
              ))}
              {current !== "new" && (
                <option value={current}>
                  Solo una nota (sigue «{APPLICATION_STATUS_LABELS[current]}»)
                </option>
              )}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor={`${ids}-date`} className="font-medium">
              Fecha <span className="font-normal text-zinc-500">(opcional, hoy por defecto)</span>
            </label>
            <input
              id={`${ids}-date`}
              type="date"
              max={today()}
              value={date}
              onChange={(e) => setDate(e.target.value)}
              className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-900"
            />
          </div>
          {target === "applied_pending" && cvs.length > 0 && (
            <div className="flex flex-col gap-1">
              <label htmlFor={`${ids}-cv`} className="font-medium">
                CV usado
              </label>
              <select
                id={`${ids}-cv`}
                value={cvKey}
                onChange={(e) => setCvKey(e.target.value)}
                className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-900"
              >
                <option value="">Sin indicar</option>
                {cvs.map((cv) => (
                  <option key={cv.key} value={cv.key}>
                    {cv.label}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-note`} className="font-medium">
            Nota{" "}
            <span className="font-normal text-zinc-500">
              {keepsStatus ? "(obligatoria)" : "(opcional)"}
            </span>
          </label>
          <textarea
            id={`${ids}-note`}
            rows={2}
            maxLength={2000}
            value={note}
            required={keepsStatus}
            onChange={(e) => setNote(e.target.value)}
            className="rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-900"
          />
        </div>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={correction}
            onChange={(e) => {
              setCorrection(e.target.checked);
              setTarget("");
            }}
          />
          Corregir un error (permite cualquier estado y queda marcado en el historial)
        </label>
        {options.length === 0 && !correction && (
          <p className="text-zinc-600 dark:text-zinc-400">
            Es un estado final. Podés agregar una nota o, si fue un error, corregirlo.
          </p>
        )}
        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={!target || saving}
            className="rounded-md bg-indigo-600 px-3 py-1 font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {saving ? "Guardando…" : "Guardar"}
          </button>
          <span className="text-zinc-500">
            Solo registra lo que hiciste: la app nunca se postula por vos.
          </span>
        </div>
        {message && <p role="status">{message}</p>}
        {error && (
          <p role="alert" className="text-red-700 dark:text-red-400">
            {error}
          </p>
        )}
      </form>

      {application.events.length > 0 && (
        <details>
          <summary className="cursor-pointer font-medium">
            Historial ({application.events.length})
          </summary>
          <ol className="mt-2 flex flex-col gap-1">
            {[...application.events].reverse().map((e) => (
              <li key={e.position}>
                <span className="font-medium">{formatDate(e.occurred_at)}</span> ·{" "}
                {EVENT_KIND_LABELS[e.kind]}
                {e.kind !== "note" &&
                  `: ${APPLICATION_STATUS_LABELS[e.from_status]} → ${APPLICATION_STATUS_LABELS[e.to_status]}`}
                {e.note && <span className="text-zinc-600 dark:text-zinc-400"> — {e.note}</span>}
              </li>
            ))}
          </ol>
        </details>
      )}
    </section>
  );
}
