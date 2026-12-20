"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { type KeyboardEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { matchingApi } from "@/lib/api/matching";
import {
  type DashboardSummary,
  type Opportunity,
  type OpportunityList,
  opportunitiesApi,
} from "@/lib/api/opportunities";
import type { PostingView } from "@/lib/api/postings";

import { AssistedPanel } from "./assisted-panel";
import { ScoreBadge } from "./evaluation-panel";
import { FiltersBar } from "./filters-bar";
import { ImportForm } from "./import-form";
import {
  APPLICATION_STATUS_LABELS,
  CONFIDENCE_LABELS,
  DISCARD_LABELS,
  VIEW_LABELS,
  WORK_MODE_LABELS,
  formatDate,
  formatDateTime,
  formatSalary,
  matchingErrorMessage,
} from "./labels";
import { PostingDetailPanel } from "./posting-detail";
import { SearchPanel } from "./search-panel";
import { SummaryCard } from "./summary-card";
import {
  DEFAULT_STATE,
  type ListState,
  PAGE_SIZE,
  parseListState,
  serializeListState,
} from "./url-state";

const VIEWS: PostingView[] = ["active", "unverified", "discarded"];

const VIEW_HELP: Record<PostingView, string> = {
  active: "Vacantes abiertas con fecha de publicación confirmada por la fuente.",
  unverified:
    "Vacantes abiertas cuya fecha no se puede verificar (estimada o desconocida): no cuentan como nuevas en las búsquedas.",
  discarded: "Descartadas por una regla o por vos. Todo descarte se puede revertir.",
};

/**
 * The opportunities dashboard. The URL is the single source of truth for the tab, filters,
 * order and page (see url-state.ts); this component reads it and writes it back.
 */
export function PostingsView() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const urlKey = searchParams.toString();
  const state = useMemo(() => parseListState(new URLSearchParams(urlKey)), [urlKey]);

  const [list, setList] = useState<OpportunityList | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [matchingNote, setMatchingNote] = useState<string | null>(null);

  const navigate = useCallback(
    (next: ListState) => {
      const query = serializeListState(next);
      router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
      setOpenId(null);
    },
    [router, pathname],
  );

  /** A filter change always goes back to the first page. */
  const update = (patch: Partial<ListState>) => navigate({ ...state, page: 1, ...patch });

  const load = useCallback(async () => {
    try {
      const fetched = await opportunitiesApi.list({
        view: state.view,
        sort: state.sort,
        limit: PAGE_SIZE,
        offset: (state.page - 1) * PAGE_SIZE,
        q: state.q || undefined,
        work_mode: state.work_mode,
        priority: state.priority,
        min_score: state.min_score ?? undefined,
        source: state.source || undefined,
        run: state.run || undefined,
        application: state.application,
      });
      setList(fetched);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [state]);

  const loadSummary = useCallback(async () => {
    try {
      setSummary(await opportunitiesApi.summary());
    } catch {
      setSummary(null); // the list still works without the summary
    }
  }, []);

  /** Evaluate what is pending (cheap and deterministic), then reload list and summary. */
  const refresh = useCallback(async () => {
    try {
      const result = await matchingApi.evaluate();
      setMatchingNote(
        result.evaluated > 0
          ? `Se evaluaron ${result.evaluated} vacante(s) contra tu perfil v${result.profile_version}.`
          : null,
      );
    } catch (e) {
      setMatchingNote(matchingErrorMessage(e));
    }
    await Promise.all([load(), loadSummary()]);
  }, [load, loadSummary]);

  const reloadAfterChange = useCallback(async () => {
    await Promise.all([load(), loadSummary()]);
  }, [load, loadSummary]);

  useEffect(() => {
    // Fetch whenever the URL state changes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  useEffect(() => {
    // Evaluate pending postings once when the page opens.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const runLabel = state.run
    ? summary?.last_run?.id === state.run
      ? `Traídas por la búsqueda del ${formatDateTime(summary.last_run.finished_at ?? summary.last_run.created_at)}`
      : "Traídas por una búsqueda"
    : null;

  return (
    <>
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">Vacantes</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Buscá en las fuentes configuradas o importá vacantes a mano. Todo pasa por la misma
          normalización, detección de duplicados y evaluación contra tu perfil.
        </p>
      </header>

      <SummaryCard
        summary={summary}
        onPriority={(priority) => update({ priority: [priority], view: "active", run: "" })}
        onRun={(run) => navigate({ ...DEFAULT_STATE, run })}
      />

      <SearchPanel onFinished={refresh} />

      <ImportForm onImported={refresh} />

      <AssistedPanel onImported={reloadAfterChange} />

      <section aria-labelledby="list-title" className="flex flex-col gap-4">
        <h2 id="list-title" className="text-xl font-semibold">
          Listado de vacantes
        </h2>

        <FiltersBar
          state={state}
          runLabel={runLabel}
          onChange={update}
          onClear={() => navigate({ ...DEFAULT_STATE, view: state.view, sort: state.sort })}
        />

        <div className="flex flex-wrap items-center justify-between gap-3">
          <Tabs current={state.view} counts={list?.counts} onSelect={(view) => update({ view })} />
          <div className="flex flex-wrap items-center gap-3">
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
                  aria-pressed={state.sort === value}
                  onClick={() => update({ sort: value })}
                  className={
                    state.sort === value
                      ? "rounded-md bg-zinc-800 px-2 py-1 text-white dark:bg-zinc-200 dark:text-zinc-900"
                      : "rounded-md border border-zinc-300 px-2 py-1 dark:border-zinc-700"
                  }
                >
                  {label}
                </button>
              ))}
            </div>
            <a
              href={opportunitiesApi.exportUrl({
                view: state.view,
                sort: state.sort,
                q: state.q || undefined,
                work_mode: state.work_mode,
                priority: state.priority,
                min_score: state.min_score ?? undefined,
                source: state.source || undefined,
                run: state.run || undefined,
                application: state.application,
              })}
              download
              className="text-sm text-indigo-700 underline dark:text-indigo-400"
            >
              Exportar CSV ({list?.total ?? 0})
            </a>
          </div>
        </div>

        <div
          role="tabpanel"
          id="postings-panel"
          aria-labelledby={`tab-${state.view}`}
          className="flex flex-col gap-3"
        >
          <p className="text-sm text-zinc-600 dark:text-zinc-400">{VIEW_HELP[state.view]}</p>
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
            <p className="italic text-zinc-500">No hay vacantes que cumplan estos filtros.</p>
          )}
          <ul className="flex flex-col gap-2">
            {list?.items.map((item) => (
              <PostingRow
                key={item.posting.id}
                item={item}
                open={openId === item.posting.id}
                onToggle={() => setOpenId(openId === item.posting.id ? null : item.posting.id)}
                onChanged={reloadAfterChange}
              />
            ))}
          </ul>
          {list && (
            <Pagination
              page={state.page}
              total={list.total}
              onPage={(page) => navigate({ ...state, page })}
            />
          )}
        </div>
      </section>
    </>
  );
}

/**
 * WAI-ARIA tabs: one tab stop for the whole tablist; arrows, Home and End move between
 * tabs (roving tabindex) and select them.
 */
function Tabs({
  current,
  counts,
  onSelect,
}: {
  current: PostingView;
  counts: Record<PostingView, number> | undefined;
  onSelect: (view: PostingView) => void;
}) {
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const index = VIEWS.indexOf(current);
    const next =
      event.key === "ArrowRight"
        ? VIEWS[(index + 1) % VIEWS.length]
        : event.key === "ArrowLeft"
          ? VIEWS[(index - 1 + VIEWS.length) % VIEWS.length]
          : event.key === "Home"
            ? VIEWS[0]
            : event.key === "End"
              ? VIEWS[VIEWS.length - 1]
              : null;
    if (!next) return;
    event.preventDefault();
    onSelect(next);
    refs.current[next]?.focus();
  }

  return (
    <div role="tablist" aria-label="Vistas" className="flex flex-wrap gap-2">
      {VIEWS.map((v) => (
        <button
          key={v}
          ref={(el) => {
            refs.current[v] = el;
          }}
          id={`tab-${v}`}
          role="tab"
          type="button"
          aria-selected={current === v}
          aria-controls="postings-panel"
          tabIndex={current === v ? 0 : -1}
          onClick={() => onSelect(v)}
          onKeyDown={onKeyDown}
          className={
            current === v
              ? "rounded-full bg-indigo-600 px-3 py-1 text-sm font-medium text-white"
              : "rounded-full bg-zinc-100 px-3 py-1 text-sm font-medium text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-300"
          }
        >
          {VIEW_LABELS[v]} ({counts?.[v] ?? 0})
        </button>
      ))}
    </div>
  );
}

function Pagination({
  page,
  total,
  onPage,
}: {
  page: number;
  total: number;
  onPage: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  if (total === 0) return null;
  const from = (page - 1) * PAGE_SIZE + 1;
  const to = Math.min(page * PAGE_SIZE, total);
  return (
    <nav aria-label="Paginación" className="flex items-center justify-between gap-3 text-sm">
      <p aria-live="polite">
        Mostrando {from}–{to} de {total}
      </p>
      {pages > 1 && (
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => onPage(page - 1)}
            className="rounded-md border border-zinc-300 px-2 py-1 disabled:opacity-40 dark:border-zinc-700"
          >
            Anterior
          </button>
          <span>
            Página {page} de {pages}
          </span>
          <button
            type="button"
            disabled={page >= pages}
            onClick={() => onPage(page + 1)}
            className="rounded-md border border-zinc-300 px-2 py-1 disabled:opacity-40 dark:border-zinc-700"
          >
            Siguiente
          </button>
        </div>
      )}
    </nav>
  );
}

function PostingRow({
  item: { posting, evaluation, application_status },
  open,
  onToggle,
  onChanged,
}: {
  item: Opportunity;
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
          <ScoreBadge score={evaluation ?? undefined} />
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
          {application_status !== "new" && (
            <span className="rounded-full bg-sky-50 px-2 text-sky-900 dark:bg-sky-950 dark:text-sky-200">
              Candidatura: {APPLICATION_STATUS_LABELS[application_status]}
            </span>
          )}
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
