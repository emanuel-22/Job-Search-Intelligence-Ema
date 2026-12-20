"use client";

import { type ChangeEvent, type FormEvent, useState } from "react";

import { ApiError } from "@/lib/api/client";
import {
  type IngestResult,
  type ManualImport,
  type WorkMode,
  compact,
  postingsApi,
} from "@/lib/api/postings";

import { WORK_MODE_LABELS, outcomeMessage } from "./labels";

const EMPTY: ManualImport = {
  text: "",
  url: "",
  title: "",
  company: "",
  location: "",
  posted_on: "",
  origin: "",
};

type Feedback = { kind: "ok" | "error"; messages: string[] };

export function ImportForm({ onImported }: { onImported: () => Promise<void> }) {
  const [form, setForm] = useState<ManualImport>(EMPTY);
  const [workMode, setWorkMode] = useState<WorkMode | "">("");
  const [page, setPage] = useState<{ name: string; html: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<Feedback | null>(null);

  const set =
    (field: keyof ManualImport) => (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setForm((current) => ({ ...current, [field]: e.target.value }));

  async function run(action: () => Promise<IngestResult[]>) {
    setSaving(true);
    setFeedback(null);
    try {
      const results = await action();
      setFeedback({ kind: "ok", messages: results.map(outcomeMessage) });
      setForm(EMPTY);
      setWorkMode("");
      setPage(null);
      await onImported();
    } catch (error) {
      const message =
        error instanceof ApiError && error.status === 422
          ? `Datos inválidos: ${error.message}`
          : (error as Error).message;
      setFeedback({ kind: "error", messages: [message] });
    } finally {
      setSaving(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.text?.trim() && !page) {
      setFeedback({
        kind: "error",
        messages: ["Pegá el texto de la vacante o elegí una página guardada."],
      });
      return;
    }
    const data = compact({ ...form, work_mode: workMode || undefined, html: page?.html });
    void run(async () => [await postingsApi.import(data)]);
  }

  async function pickFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const content = await file.text();
    const name = file.name.toLowerCase();
    if (name.endsWith(".json")) {
      let items: ManualImport[];
      try {
        const data = JSON.parse(content) as ManualImport[] | { items: ManualImport[] };
        items = Array.isArray(data) ? data : data.items;
        if (!Array.isArray(items)) throw new Error();
      } catch {
        setFeedback({
          kind: "error",
          messages: ['El JSON debe ser una lista de vacantes o un objeto {"items": [...]}.'],
        });
        return;
      }
      void run(() => postingsApi.importBatch(items));
    } else if (name.endsWith(".html") || name.endsWith(".htm")) {
      setPage({ name: file.name, html: content });
      setFeedback(null);
    } else {
      setForm((current) => ({ ...current, text: content }));
      setFeedback(null);
    }
  }

  const input =
    "rounded-md border border-zinc-300 bg-white px-2 py-1.5 dark:border-zinc-700 dark:bg-zinc-950";

  return (
    <form
      onSubmit={submit}
      aria-labelledby="import-title"
      className="flex flex-col gap-3 rounded-lg border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900"
    >
      <h2 id="import-title" className="text-xl font-semibold">
        Importar una vacante
      </h2>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        Pegá el texto (un aviso, un post de un reclutador), elegí una página guardada con Ctrl+S
        (.html) o un archivo .json con varias vacantes. El enlace se guarda pero no se visita: el
        sistema nunca entra a LinkedIn ni a otros portales por vos.
      </p>

      <label className="flex flex-col gap-1 text-sm">
        Texto de la vacante
        <textarea
          value={form.text}
          onChange={set("text")}
          rows={6}
          className={input}
          placeholder="Pegá acá el aviso completo…"
        />
      </label>

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <label className="flex items-center gap-2">
          <span>Archivo (.html, .json, .txt)</span>
          <input
            type="file"
            accept=".html,.htm,.json,.txt,.md"
            onChange={(e) => void pickFile(e)}
            className="text-sm"
          />
        </label>
        {page && (
          <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-indigo-800 dark:bg-indigo-950 dark:text-indigo-200">
            Página cargada: {page.name}{" "}
            <button type="button" onClick={() => setPage(null)} className="underline">
              quitar
            </button>
          </span>
        )}
      </div>

      <details>
        <summary className="cursor-pointer text-sm font-medium">
          Datos opcionales (corrigen lo que se detecta automáticamente)
        </summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <label className="flex flex-col gap-1 text-sm sm:col-span-2">
            Enlace de la vacante
            <input
              type="url"
              value={form.url}
              onChange={set("url")}
              className={input}
              placeholder="https://…"
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Puesto
            <input value={form.title} onChange={set("title")} className={input} />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Empresa
            <input value={form.company} onChange={set("company")} className={input} />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Ubicación
            <input value={form.location} onChange={set("location")} className={input} />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Modalidad
            <select
              value={workMode}
              onChange={(e) => setWorkMode(e.target.value as WorkMode | "")}
              className={input}
            >
              <option value="">Detectar del texto</option>
              {(["remote", "hybrid", "onsite"] as const).map((mode) => (
                <option key={mode} value={mode}>
                  {WORK_MODE_LABELS[mode]}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Fecha de publicación
            <input
              type="date"
              value={form.posted_on}
              onChange={set("posted_on")}
              className={input}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Dónde la encontraste
            <input
              value={form.origin}
              onChange={set("origin")}
              className={input}
              placeholder="LinkedIn, Startups Argentina…"
            />
          </label>
        </div>
      </details>

      {feedback && (
        <div
          role={feedback.kind === "error" ? "alert" : "status"}
          className={
            feedback.kind === "error"
              ? "text-sm text-red-700 dark:text-red-400"
              : "text-sm text-emerald-800 dark:text-emerald-300"
          }
        >
          {feedback.messages.map((m) => (
            <p key={m}>{m}</p>
          ))}
        </div>
      )}

      <button
        type="submit"
        disabled={saving}
        className="self-start rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
      >
        {saving ? "Importando…" : "Importar"}
      </button>
    </form>
  );
}
