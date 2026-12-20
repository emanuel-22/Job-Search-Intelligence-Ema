"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import {
  type PostingDetail,
  type PostingList,
  type PostingSummary,
  type PostingView,
  postingsApi,
} from "@/lib/api/postings";
import { type Score, matchingApi } from "@/lib/api/matching";

import { AssistedPanel } from "./assisted-panel";
import { EvaluationPanel, ScoreBadge } from "./evaluation-panel";
import { ImportForm } from "./import-form";
import { SearchPanel } from "./search-panel";
import {
  CHANGE_LABELS,
  CONFIDENCE_LABELS,
  DISCARD_LABELS,
  VIEW_LABELS,
  WORK_MODE_LABELS,
  formatDate,
  formatSalary,
  matchingErrorMessage,
} from "./labels";

const VIEWS: PostingView[] = ["active", "unverified", "discarded"];

type SortOrder = "recent" | "fit";

/** Best estimated compatibility first; excluded or unscored postings last. */
export function sortByFit(items: PostingSummary[], scores: Record<string, Score>) {
  const value = (id: string) => {
    const s = scores[id];
    return !s || s.status === "excluded" || s.score === null ? -1 : s.score;
  };
  return [...items].sort((a, b) => value(b.id) - value(a.id));
}

const VIEW_HELP: Record<PostingView, string> = {
  active: "Vacantes abiertas con fecha de publicación confirmada por la fuente.",
  unverified:
    "Vacantes abiertas cuya fecha no se puede verificar (estimada o desconocida): no cuentan como nuevas en las búsquedas.",
  discarded: "Descartadas por una regla o por vos. Todo descarte se puede revertir.",
};

export function PostingsView() {
  const [view, setView] = useState<PostingView>("active");
  const [query, setQuery] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [list, setList] = useState<PostingList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [scores, setScores] = useState<Record<string, Score>>({});
  const [sort, setSort] = useState<SortOrder>("recent");
  const [matchingNote, setMatchingNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const fetched = await postingsApi.list(view, appliedQuery || undefined);
      setList(fetched);
      setError(null);
      const found = await matchingApi.scores(fetched.items.map((p) => p.id));
      setScores(Object.fromEntries(found.map((s) => [s.posting_id, s])));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [view, appliedQuery]);

  /** Evaluate what is pending (cheap and deterministic), then reload the list. */
  const refresh = useCallback(async () => {
    try {
      const summary = await matchingApi.evaluate();
      setMatchingNote(
        summary.evaluated > 0
          ? `Se evaluaron ${summary.evaluated} vacante(s) contra tu perfil v${summary.profile_version}.`
          : null,
      );
    } catch (e) {
      setMatchingNote(matchingErrorMessage(e));
    }
    await load();
  }, [load]);

  useEffect(() => {
    // Fetch on mount and whenever the tab or the search changes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  useEffect(() => {
    // Evaluate pending postings once when the page opens.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const items = list ? (sort === "fit" ? sortByFit(list.items, scores) : list.items) : [];

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAppliedQuery(query.trim());
  }

  return (
    <>
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">Vacantes</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Buscá en las fuentes configuradas o importá vacantes a mano. Todo pasa por la misma
          normalización y detección de duplicados.
        </p>
      </header>

      <SearchPanel onFinished={refresh} />

      <ImportForm onImported={refresh} />

      <AssistedPanel onImported={load} />

      <section aria-labelledby="list-title" className="flex flex-col gap-4">
        <h2 id="list-title" className="sr-only">
          Listado de vacantes
        </h2>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div role="tablist" aria-label="Vistas" className="flex flex-wrap gap-2">
            {VIEWS.map((v) => (
              <button
                key={v}
                role="tab"
                type="button"
                aria-selected={view === v}
                onClick={() => {
                  setView(v);
                  setOpenId(null);
                }}
                className={
                  view === v
                    ? "rounded-full bg-indigo-600 px-3 py-1 text-sm font-medium text-white"
                    : "rounded-full bg-zinc-100 px-3 py-1 text-sm font-medium text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-300"
                }
              >
                {VIEW_LABELS[v]} ({list?.counts[v] ?? 0})
              </button>
            ))}
          </div>
          <form onSubmit={search} role="search" className="flex gap-2">
            <label className="sr-only" htmlFor="posting-search">
              Buscar por puesto o empresa
            </label>
            <input
              id="posting-search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Puesto o empresa"
              className="rounded-md border border-zinc-300 bg-white px-2 py-1 text-sm dark:border-zinc-700 dark:bg-zinc-950"
            />
            <button
              type="submit"
              className="rounded-md border border-zinc-300 px-2 py-1 text-sm dark:border-zinc-700"
            >
              Buscar
            </button>
          </form>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-zinc-600 dark:text-zinc-400">{VIEW_HELP[view]}</p>
          <div role="group" aria-label="Orden" className="flex gap-1 text-sm">
            {(
              [
                ["recent", "Más recientes"],
                ["fit", "Mayor compatibilidad"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={sort === value}
                onClick={() => setSort(value)}
                className={
                  sort === value
                    ? "rounded-md bg-zinc-800 px-2 py-1 text-white dark:bg-zinc-200 dark:text-zinc-900"
                    : "rounded-md border border-zinc-300 px-2 py-1 dark:border-zinc-700"
                }
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        {matchingNote && (
          <p role="status" className="text-sm text-zinc-600 dark:text-zinc-400">
            {matchingNote}
          </p>
        )}

        {error && (
          <p role="alert" className="text-red-700 dark:text-red-400">
            No se pudo cargar el listado: {error}
          </p>
        )}
        {list && list.items.length === 0 && (
          <p className="italic text-zinc-500">No hay vacantes en esta vista.</p>
        )}
        <ul className="flex flex-col gap-2">
          {items.map((posting) => (
            <PostingRow
              key={posting.id}
              posting={posting}
              score={scores[posting.id]}
              open={openId === posting.id}
              onToggle={() => setOpenId(openId === posting.id ? null : posting.id)}
              onChanged={load}
            />
          ))}
        </ul>
      </section>
    </>
  );
}

function PostingRow({
  posting,
  score,
  open,
  onToggle,
  onChanged,
}: {
  posting: PostingSummary;
  score: Score | undefined;
  open: boolean;
  onToggle: () => void;
  onChanged: () => Promise<void>;
}) {
  const salary = formatSalary(posting);
  const date = posting.reposted_at
    ? `Republicada ${formatDate(posting.reposted_at)}`
    : posting.posted_at
      ? `Publicada ${formatDate(posting.posted_at)}`
      : `Importada ${formatDate(posting.first_discovered_at)}`;

  return (
    <li className="rounded-lg border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full flex-col gap-1 px-4 py-3 text-left"
      >
        <span className="flex flex-wrap items-center gap-2 font-medium">
          <ScoreBadge score={score} />
          {posting.title}
          {posting.company && (
            <span className="font-normal text-zinc-600 dark:text-zinc-400">
              {" "}
              · {posting.company}
            </span>
          )}
        </span>
        <span className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-zinc-600 dark:text-zinc-400">
          <span>{WORK_MODE_LABELS[posting.work_mode]}</span>
          {posting.location && <span>{posting.location}</span>}
          {salary && <span>{salary}</span>}
          <span>
            {date} · {CONFIDENCE_LABELS[posting.date_confidence]}
          </span>
          {posting.discard_reason && (
            <span className="text-amber-700 dark:text-amber-400">
              Descartada: {DISCARD_LABELS[posting.discard_reason] ?? posting.discard_reason}
            </span>
          )}
        </span>
      </button>
      {open && <PostingDetailPanel id={posting.id} onChanged={onChanged} />}
    </li>
  );
}

function PostingDetailPanel({ id, onChanged }: { id: string; onChanged: () => Promise<void> }) {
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
  const link = detail.apply_url ?? detail.canonical_url;

  return (
    <div className="flex flex-col gap-3 border-t border-zinc-200 px-4 py-3 text-sm dark:border-zinc-800">
      <EvaluationPanel postingId={id} />
      <dl className="grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-[max-content_1fr]">
        {link && (
          <>
            <dt className="font-medium">Enlace</dt>
            <dd>
              <a
                href={link}
                target="_blank"
                rel="noopener noreferrer"
                className="break-all text-indigo-700 underline dark:text-indigo-400"
              >
                {link}
              </a>
            </dd>
          </>
        )}
        {detail.apply_email && (
          <>
            <dt className="font-medium">Postulación por email</dt>
            <dd>{detail.apply_email}</dd>
          </>
        )}
        {detail.seniority && (
          <>
            <dt className="font-medium">Seniority detectado</dt>
            <dd>{detail.seniority}</dd>
          </>
        )}
        <dt className="font-medium">Vista por última vez</dt>
        <dd>{formatDate(detail.last_seen_at)}</dd>
      </dl>

      <div>
        <h3 className="font-medium">Apariciones ({detail.sightings.length})</h3>
        <ul className="list-disc pl-5">
          {detail.sightings.map((s) => (
            <li key={s.id}>
              {formatDate(s.seen_at)} · {s.source_label} · {CHANGE_LABELS[s.change]}
              {s.matched_by && ` (coincidencia por ${s.matched_by})`}
            </li>
          ))}
        </ul>
      </div>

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
