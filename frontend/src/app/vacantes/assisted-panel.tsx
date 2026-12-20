"use client";

import { type FormEvent, useState } from "react";

import {
  type AssistedImportResult,
  type AssistedPackage,
  type AssistedTool,
  matchingApi,
} from "@/lib/api/matching";

import { matchingErrorMessage } from "./labels";

const TOOLS: { value: AssistedTool; label: string }[] = [
  { value: "claude", label: "Claude" },
  { value: "chatgpt", label: "ChatGPT" },
  { value: "gemini", label: "Gemini" },
  { value: "other", label: "Otro" },
];

/**
 * Assisted evaluation (ADR-0017): JSIS prepares a package that you paste into your own
 * assistant; JSIS never contacts the assistant. The answer is validated before it is stored.
 */
export function AssistedPanel({ onImported }: { onImported: () => Promise<void> }) {
  const [limit, setLimit] = useState(5);
  const [pkg, setPkg] = useState<AssistedPackage | null>(null);
  const [copied, setCopied] = useState(false);
  const [tool, setTool] = useState<AssistedTool>("claude");
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<AssistedImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function generate() {
    setBusy(true);
    setError(null);
    setCopied(false);
    try {
      setPkg(await matchingApi.exportPackage(limit));
    } catch (e) {
      setError(matchingErrorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    if (!pkg) return;
    try {
      await navigator.clipboard.writeText(pkg.prompt);
      setCopied(true);
    } catch {
      setError("No se pudo copiar: seleccioná el texto y copialo a mano.");
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult(await matchingApi.importResponse(tool, answer));
      setAnswer("");
      await onImported();
    } catch (e) {
      setError(matchingErrorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
      <summary className="cursor-pointer font-medium">
        Evaluación asistida con Claude, ChatGPT o Gemini
      </summary>
      <div className="mt-3 flex flex-col gap-4 text-sm">
        <p className="text-zinc-600 dark:text-zinc-400">
          Generá un paquete con las mejores vacantes y tu perfil resumido (sin nombre, contacto,
          empresas ni salario), pegalo en tu asistente y traé su respuesta JSON. JSIS no se conecta
          con el asistente: la valida y recalcula el puntaje con sus propias reglas.
        </p>

        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1">
            Vacantes en el paquete
            <input
              type="number"
              min={1}
              max={20}
              value={limit}
              onChange={(e) => setLimit(Math.min(20, Math.max(1, Number(e.target.value) || 1)))}
              className="w-24 rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-950"
            />
          </label>
          <button
            type="button"
            onClick={() => void generate()}
            disabled={busy}
            className="rounded-md bg-indigo-600 px-3 py-1.5 font-medium text-white disabled:opacity-50"
          >
            Generar paquete
          </button>
        </div>

        {pkg && (
          <div className="flex flex-col gap-2">
            <div className="flex items-center gap-3">
              <span>
                Paquete con {pkg.posting_ids.length} vacante(s) · perfil v{pkg.profile_version}
              </span>
              <button
                type="button"
                onClick={() => void copy()}
                className="rounded-md border border-zinc-300 px-2 py-1 dark:border-zinc-700"
              >
                {copied ? "Copiado" : "Copiar paquete"}
              </button>
            </div>
            <label className="sr-only" htmlFor="assisted-package">
              Paquete de evaluación
            </label>
            <textarea
              id="assisted-package"
              readOnly
              value={pkg.prompt}
              rows={6}
              className="rounded-md border border-zinc-300 bg-zinc-50 p-2 font-mono text-xs dark:border-zinc-700 dark:bg-zinc-950"
            />
          </div>
        )}

        <form onSubmit={submit} className="flex flex-col gap-2">
          <label className="flex flex-col gap-1">
            Asistente usado
            <select
              value={tool}
              onChange={(e) => setTool(e.target.value as AssistedTool)}
              className="w-40 rounded-md border border-zinc-300 bg-white px-2 py-1 dark:border-zinc-700 dark:bg-zinc-950"
            >
              {TOOLS.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            Respuesta del asistente (JSON)
            <textarea
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              rows={6}
              className="rounded-md border border-zinc-300 bg-white p-2 font-mono text-xs dark:border-zinc-700 dark:bg-zinc-950"
            />
          </label>
          <div>
            <button
              type="submit"
              disabled={busy || answer.trim().length < 2}
              className="rounded-md bg-indigo-600 px-3 py-1.5 font-medium text-white disabled:opacity-50"
            >
              Importar respuesta
            </button>
          </div>
        </form>

        {error && (
          <p role="alert" className="text-red-700 dark:text-red-400">
            {error}
          </p>
        )}
        {result && (
          <div role="status">
            <p>
              Importadas {result.imported.length} evaluación(es). Requisitos corregidos por
              validación: {result.degraded}.
            </p>
            {result.rejected.length > 0 && (
              <ul className="list-disc pl-5 text-amber-800 dark:text-amber-300">
                {result.rejected.map((r, i) => (
                  <li key={i}>
                    {r.posting_id ?? "?"}: {r.error}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </details>
  );
}
