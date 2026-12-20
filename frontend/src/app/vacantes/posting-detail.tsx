"use client";

import { type ReactNode, useEffect, useState } from "react";

import { type PostingDetail, postingsApi } from "@/lib/api/postings";

import { ApplicationPanel } from "./application-panel";
import { EvaluationPanel } from "./evaluation-panel";
import {
  APPLY_CHANNEL_LABELS,
  CHANGE_LABELS,
  CONFIDENCE_LABELS,
  DISCARD_LABELS,
  WORK_MODE_LABELS,
  formatDate,
  formatSalary,
} from "./labels";

const DATE_SOURCE_LABELS: Record<string, string> = {
  api_field: "informada por la fuente",
  structured_data: "informada por la página",
  user_input: "ingresada por vos",
  relative_text: "deducida de un texto relativo",
  none: "sin fecha publicada",
};

/** Every minimum field of an opportunity (PRD §4.6), the score breakdown and my candidacy. */
export function PostingDetailPanel({
  id,
  onChanged,
}: {
  id: string;
  onChanged: () => Promise<void>;
}) {
  const [detail, setDetail] = useState<PostingDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    postingsApi
      .get(id)
      .then((d) => !cancelled && setDetail(d))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [id]);

  async function act(action: () => Promise<PostingDetail>) {
    try {
      setDetail(await action());
      await onChanged();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (error)
    return (
      <p role="alert" className="px-4 pb-3 text-sm text-red-700">
        {error}
      </p>
    );
  if (!detail) return <p className="px-4 pb-3 text-sm">Cargando…</p>;

  const discarded = detail.status !== "open";
  const sources = [...new Set(detail.sightings.map((s) => s.source_label))];
  const published = detail.reposted_at
    ? `Republicada el ${formatDate(detail.reposted_at)}`
    : detail.posted_at
      ? formatDate(detail.posted_at)
      : "Sin fecha publicada";
  const salary = formatSalary(detail);

  return (
    <div className="flex flex-col gap-4 border-t border-zinc-200 px-4 py-3 text-sm dark:border-zinc-800">
      <EvaluationPanel postingId={id} />

      <ApplicationPanel postingId={id} onChanged={onChanged} />

      <dl className="grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-[max-content_1fr]">
        <Field label="Empresa">{detail.company ?? "Sin informar"}</Field>
        <Field label="Puesto">{detail.title}</Field>
        <Field label="Fecha de publicación">
          {published} · {CONFIDENCE_LABELS[detail.date_confidence]}
          {DATE_SOURCE_LABELS[detail.date_source] && ` (${DATE_SOURCE_LABELS[detail.date_source]})`}
        </Field>
        <Field label="Ubicación">{detail.location ?? "Sin informar"}</Field>
        <Field label="Modalidad">{WORK_MODE_LABELS[detail.work_mode]}</Field>
        {detail.employment_type && <Field label="Tipo de empleo">{detail.employment_type}</Field>}
        {detail.seniority && <Field label="Seniority detectado">{detail.seniority}</Field>}
        {salary && <Field label="Salario publicado">{salary}</Field>}
        <Field label={sources.length > 1 ? "Fuentes" : "Fuente"}>
          {sources.join(", ") || detail.source_key}
        </Field>
        <Field label="Enlace original">
          {detail.canonical_url ? <ExternalLink href={detail.canonical_url} /> : "Sin enlace"}
        </Field>
        <Field label="Canal de postulación">
          {APPLY_CHANNEL_LABELS[detail.apply_channel] ?? detail.apply_channel}
        </Field>
        {detail.apply_url && detail.apply_url !== detail.canonical_url && (
          <Field label="Enlace de postulación">
            <ExternalLink href={detail.apply_url} />
          </Field>
        )}
        <Field label="Correo publicado">{detail.apply_email ?? "No publica un correo"}</Field>
        <Field label="Vista por última vez">{formatDate(detail.last_seen_at)}</Field>
        {detail.closed_at && <Field label="Cerrada">{formatDate(detail.closed_at)}</Field>}
      </dl>

      {detail.discards
        .filter((d) => !d.reverted_at)
        .map((d) => (
          <p key={d.id} className="text-amber-800 dark:text-amber-300">
            Motivo del descarte: {DISCARD_LABELS[d.reason] ?? d.reason}
            {d.detail && ` — ${d.detail}`}
          </p>
        ))}

      <details>
        <summary className="cursor-pointer font-medium">Descripción</summary>
        <p className="mt-2 max-h-96 overflow-y-auto whitespace-pre-wrap">{detail.description}</p>
      </details>

      <details>
        <summary className="cursor-pointer font-medium">
          Apariciones ({detail.sightings.length})
        </summary>
        <ul className="mt-2 list-disc pl-5">
          {detail.sightings.map((s) => (
            <li key={s.id}>
              {formatDate(s.seen_at)} · {s.source_label} · {CHANGE_LABELS[s.change]}
              {s.matched_by && ` (coincidencia por ${s.matched_by})`}
            </li>
          ))}
        </ul>
      </details>

      <div>
        {discarded ? (
          <button
            type="button"
            onClick={() => void act(() => postingsApi.restore(id))}
            className="rounded-md border border-zinc-300 px-2 py-1 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
          >
            Restaurar
          </button>
        ) : (
          <button
            type="button"
            onClick={() => void act(() => postingsApi.discard(id))}
            className="rounded-md border border-zinc-300 px-2 py-1 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
          >
            Descartar
          </button>
        )}
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="font-medium">{label}</dt>
      <dd>{children}</dd>
    </>
  );
}

function ExternalLink({ href }: { href: string }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="break-all text-indigo-700 underline dark:text-indigo-400"
    >
      {href}
      <span className="sr-only"> (se abre en una pestaña nueva)</span>
    </a>
  );
}
