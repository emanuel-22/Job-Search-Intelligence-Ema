"use client";

import { useEffect, useState } from "react";

import { type Evaluation, type Score, matchingApi } from "@/lib/api/matching";

import {
  CATEGORY_LABELS,
  CONFIDENCE_LEVEL_LABELS,
  PRIORITY_LABELS,
  PRIORITY_STYLES,
  RECOMMENDATION_LABELS,
  VERDICT_LABELS,
  VERDICT_STYLES,
  extractorLabel,
  formatDateTime,
} from "./labels";

/** Compact badge for a posting row: score + priority. */
export function ScoreBadge({ score }: { score: Score | undefined }) {
  if (!score) return null;
  const text =
    score.status === "excluded"
      ? PRIORITY_LABELS.excluded
      : score.score === null
        ? "Sin puntaje"
        : `${Math.round(score.score)}/100`;
  return (
    <span
      className={`rounded-full px-2 py-0.5 text-xs font-medium ${PRIORITY_STYLES[score.priority]}`}
      title={`${PRIORITY_LABELS[score.priority]} · compatibilidad estimada`}
    >
      {text}
    </span>
  );
}

/** The full breakdown of an evaluation: how the estimated compatibility was computed. */
export function EvaluationPanel({ postingId }: { postingId: string }) {
  const [evaluation, setEvaluation] = useState<Evaluation | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    matchingApi
      .get(postingId)
      .then((e) => !cancelled && setEvaluation(e))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [postingId]);

  if (error) return <p className="text-red-700">No se pudo cargar la evaluación: {error}</p>;
  if (evaluation === undefined) return <p>Cargando evaluación…</p>;
  if (evaluation === null)
    return <p className="italic text-zinc-500">Esta vacante todavía no fue evaluada.</p>;

  const e = evaluation;
  const evaluable = e.requirements.filter((r) => r.category !== "other");
  const other = e.requirements.filter((r) => r.category === "other");

  return (
    <section aria-label="Evaluación" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h3 className="font-medium">Compatibilidad estimada</h3>
        <span className="text-2xl font-semibold">{e.score === null ? "—" : `${e.score}/100`}</span>
        <span className={`rounded-full px-2 py-0.5 text-xs ${PRIORITY_STYLES[e.priority]}`}>
          {PRIORITY_LABELS[e.priority]}
        </span>
        <span>Recomendación: {RECOMMENDATION_LABELS[e.recommendation]}</span>
        <span className="text-zinc-600 dark:text-zinc-400">
          Confianza {CONFIDENCE_LEVEL_LABELS[e.confidence]}
        </span>
      </div>
      <p>{e.rationale}</p>
      {!e.current && (
        <p className="text-amber-800 dark:text-amber-300">
          La vacante, tu perfil o la configuración cambiaron desde esta evaluación.
        </p>
      )}

      {e.exclusions.length > 0 && (
        <ul className="list-disc pl-5 text-red-800 dark:text-red-300">
          {e.exclusions.map((x) => (
            <li key={x.reason}>{x.detail}</li>
          ))}
        </ul>
      )}

      {e.score !== null && (
        <div>
          <h4 className="font-medium">Cómo se calculó</h4>
          <ul className="list-disc pl-5">
            <li>Requisitos cumplidos (ponderados): {e.base_score}/100</li>
            {e.adjustments.map((a) => (
              <li key={a.key}>
                {a.points > 0 ? "+" : ""}
                {a.points} · {a.label}
              </li>
            ))}
          </ul>
        </div>
      )}

      {e.recommended_cv && (
        <p>
          <span className="font-medium">CV sugerido:</span> {e.recommended_cv.label}
          {e.cv_reason && (
            <span className="text-zinc-600 dark:text-zinc-400"> — {e.cv_reason}</span>
          )}
        </p>
      )}

      {evaluable.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <caption className="sr-only">Requisitos y evidencia</caption>
            <thead>
              <tr className="border-b border-zinc-200 dark:border-zinc-800">
                <th scope="col" className="py-1 pr-3 font-medium">
                  Requisito
                </th>
                <th scope="col" className="py-1 pr-3 font-medium">
                  Tipo
                </th>
                <th scope="col" className="py-1 pr-3 font-medium">
                  Resultado
                </th>
                <th scope="col" className="py-1 font-medium">
                  Evidencia de tu perfil
                </th>
              </tr>
            </thead>
            <tbody>
              {evaluable.map((r) => (
                <tr
                  key={r.position}
                  className="border-b border-zinc-100 align-top dark:border-zinc-800"
                >
                  <td className="py-1 pr-3">
                    <span title={r.quote ?? undefined}>{r.text}</span>
                    {r.implicit && (
                      <span className="block text-xs text-zinc-500">
                        Implícito: la vacante está escrita en ese idioma.
                      </span>
                    )}
                  </td>
                  <td className="py-1 pr-3">
                    {CATEGORY_LABELS[r.category]} · {r.kind === "must" ? "excluyente" : "deseable"}
                  </td>
                  <td className={`py-1 pr-3 font-medium ${VERDICT_STYLES[r.verdict]}`}>
                    {VERDICT_LABELS[r.verdict]}
                    {r.degraded && (
                      <span className="block text-xs font-normal">Corregido por validación</span>
                    )}
                  </td>
                  <td className="py-1">
                    {r.evidence.map((ev) => ev.label).join("; ")}
                    {r.note && <span className="block text-xs text-zinc-500">{r.note}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {other.length > 0 && (
        <details>
          <summary className="cursor-pointer">Otros puntos (no se puntúan): {other.length}</summary>
          <ul className="list-disc pl-5">
            {other.map((r) => (
              <li key={r.position}>{r.text}</li>
            ))}
          </ul>
        </details>
      )}
      <p className="text-xs text-zinc-500">
        Evaluada con {extractorLabel(e.extractor)} el {formatDateTime(e.evaluated_at)} · perfil v
        {e.profile_version} · configuración v{e.scoring_version}. Es una estimación de
        compatibilidad con tu perfil, no una probabilidad de contratación.
      </p>
    </section>
  );
}
