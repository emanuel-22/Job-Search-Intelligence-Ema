"use client";

import Link from "next/link";
import { type ReactNode, useEffect, useState } from "react";

import {
  type Gap,
  type Intelligence,
  type RequirementCategory,
  type Scope,
  intelligenceApi,
} from "@/lib/api/intelligence";

import { WORK_MODE_LABELS } from "../vacantes/labels";

const CATEGORY_LABELS: Record<RequirementCategory, string> = {
  skill: "Habilidad",
  experience: "Experiencia",
  language: "Idioma",
  education: "Formación",
  other: "Otro",
};

/** Below this many postings an average says little: the UI flags it. */
const SMALL_SAMPLE = 3;

const percent = (share: number) => `${Math.round(share * 100)} %`;
const score = (value: number | null) => (value === null ? "—" : value.toFixed(1));

/**
 * Career Intelligence over the analyzed postings. Every figure is about *these* postings,
 * never about the job market in general (RF-C3), and the page says so up front.
 */
export function IntelligenceView() {
  const [scope, setScope] = useState<Scope>("open");
  const [data, setData] = useState<Intelligence | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    intelligenceApi
      .get(scope)
      .then((d) => {
        if (cancelled) return;
        setData(d);
        setError(null);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [scope]);

  const versions = data?.profile_versions ?? [];

  return (
    <>
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">Inteligencia de carrera</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Qué piden las vacantes que analizaste y cómo encaja tu perfil: habilidades más pedidas,
          brechas que se repiten, roles con mayor compatibilidad y modalidades.
        </p>
      </header>

      <div role="group" aria-label="Vacantes incluidas" className="flex flex-wrap gap-2 text-sm">
        <ScopeButton pressed={scope === "open"} onClick={() => setScope("open")}>
          Abiertas
        </ScopeButton>
        <ScopeButton pressed={scope === "all"} onClick={() => setScope("all")}>
          Todas (incluye descartadas y cerradas)
        </ScopeButton>
      </div>

      {error && (
        <p role="alert" className="text-red-700 dark:text-red-400">
          No se pudo calcular: {error}
        </p>
      )}
      {data === null && !error && <p>Calculando…</p>}

      {data && (
        <>
          <p
            role="note"
            className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-100"
          >
            Calculado sobre <strong>{data.analyzed} vacantes analizadas</strong>
            {versions.length > 0 && ` con tu perfil ${versions.map((v) => `v${v}`).join(", ")}`}.
            Describe esas vacantes, no el mercado laboral en general.
          </p>

          <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Stat label="Vacantes analizadas" value={data.analyzed} />
            <Stat
              label="Sin evaluar todavía"
              value={data.unscored}
              hint={data.unscored > 0 ? "Se evalúan al abrir Vacantes." : undefined}
            />
            <Stat
              label="Excluidas por tus filtros"
              value={data.excluded}
              hint="No se cuentan: no llegan a analizarse."
            />
          </dl>

          {data.analyzed === 0 ? (
            <p className="italic text-zinc-500">
              Todavía no hay vacantes analizadas. Buscá o importá vacantes en{" "}
              <Link href="/vacantes" className="text-indigo-700 underline dark:text-indigo-400">
                Vacantes
              </Link>{" "}
              y cargá tu perfil para evaluarlas.
            </p>
          ) : (
            <>
              <Section
                id="skills"
                title="Habilidades más pedidas"
                help="Cada vacante cuenta una vez por habilidad. «Tu perfil» dice en cuántas la cumplís, en parte o no."
              >
                <Table
                  caption="Habilidades más pedidas en las vacantes analizadas"
                  head={["Habilidad", "Vacantes", "Excluyente en", "Tu perfil"]}
                >
                  {data.skills.map((s) => (
                    <tr key={s.skill}>
                      <th scope="row" className="font-medium">
                        {s.skill}
                      </th>
                      <td>
                        <Bar value={s.share} text={`${s.postings} (${percent(s.share)})`} />
                      </td>
                      <td className="tabular-nums">{s.must}</td>
                      <td className="text-zinc-600 dark:text-zinc-400">
                        {coverage(s.met, s.partial, s.unmet, s.unknown)}
                      </td>
                    </tr>
                  ))}
                </Table>
              </Section>

              <Section
                id="gaps"
                title="Brechas recurrentes"
                help="Requisitos que no cumplís, ordenados por cuántas vacantes los piden."
              >
                <GapTable
                  caption="Requisitos que no cumplís"
                  gaps={data.gaps}
                  total={data.analyzed}
                />
              </Section>

              <Section
                id="to-improve"
                title="A reforzar"
                help="Requisitos que cumplís en parte (por ejemplo, un nivel de idioma menor al pedido)."
              >
                <GapTable
                  caption="Requisitos que cumplís en parte"
                  gaps={data.to_improve}
                  total={data.analyzed}
                />
              </Section>

              <Section
                id="roles"
                title="Roles con mayor compatibilidad"
                help="Compatibilidad estimada promedio por tipo de rol detectado (0–100). No es una probabilidad de contratación."
              >
                <Table
                  caption="Compatibilidad por tipo de rol"
                  head={["Rol", "Vacantes", "Promedio", "Máxima", "Prioridad alta"]}
                >
                  {data.roles.map((r) => (
                    <tr key={r.role_family ?? "none"}>
                      <th scope="row" className="font-medium">
                        {r.label}
                      </th>
                      <td className="tabular-nums">
                        {r.postings}
                        {r.postings < SMALL_SAMPLE && (
                          <span className="text-zinc-500"> (pocas: tomalo con cautela)</span>
                        )}
                      </td>
                      <td>
                        <Bar value={(r.avg_score ?? 0) / 100} text={score(r.avg_score)} />
                      </td>
                      <td className="tabular-nums">{score(r.max_score)}</td>
                      <td className="tabular-nums">{r.high}</td>
                    </tr>
                  ))}
                </Table>
              </Section>

              <Section
                id="work-modes"
                title="Modalidades"
                help="Cuántas vacantes analizadas hay de cada modalidad y su compatibilidad promedio."
              >
                <Table
                  caption="Modalidades de las vacantes analizadas"
                  head={["Modalidad", "Vacantes", "Promedio", "Prioridad alta"]}
                >
                  {data.work_modes.map((w) => (
                    <tr key={w.work_mode}>
                      <th scope="row" className="font-medium">
                        {WORK_MODE_LABELS[w.work_mode]}
                      </th>
                      <td>
                        <Bar value={w.share} text={`${w.postings} (${percent(w.share)})`} />
                      </td>
                      <td className="tabular-nums">{score(w.avg_score)}</td>
                      <td className="tabular-nums">{w.high}</td>
                    </tr>
                  ))}
                </Table>
              </Section>
            </>
          )}
        </>
      )}
    </>
  );
}

function coverage(met: number, partial: number, unmet: number, unknown: number): string {
  const parts = [
    met && `cumple ${met}`,
    partial && `en parte ${partial}`,
    unmet && `no ${unmet}`,
    unknown && `sin dato ${unknown}`,
  ].filter(Boolean);
  return parts.join(" · ") || "—";
}

function GapTable({ caption, gaps, total }: { caption: string; gaps: Gap[]; total: number }) {
  if (gaps.length === 0) return <p className="italic text-zinc-500">Ninguno.</p>;
  return (
    <Table caption={caption} head={["Requisito", "Tipo", "Vacantes", "Excluyente en"]}>
      {gaps.map((g) => (
        <tr key={`${g.category}:${g.label}`}>
          <th scope="row" className="font-medium">
            {g.label}
          </th>
          <td>{CATEGORY_LABELS[g.category]}</td>
          <td>
            <Bar
              value={g.postings / total}
              text={`${g.postings} (${percent(g.postings / total)})`}
            />
          </td>
          <td className="tabular-nums">{g.must}</td>
        </tr>
      ))}
    </Table>
  );
}

/**
 * A thin horizontal bar (one hue, rounded data end) beside its value as text. The number is
 * the data; the bar only helps compare rows at a glance, so it is hidden from screen readers.
 */
function Bar({ value, text }: { value: number; text: string }) {
  const width = `${Math.max(0, Math.min(1, value)) * 100}%`;
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-24 shrink-0 sm:w-40" aria-hidden="true">
        <div className="h-2 rounded-r bg-indigo-500 dark:bg-indigo-400" style={{ width }} />
      </div>
      <span className="tabular-nums">{text}</span>
    </div>
  );
}

function Section({
  id,
  title,
  help,
  children,
}: {
  id: string;
  title: string;
  help: string;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col gap-2">
      <h2 id={`${id}-title`} className="text-xl font-semibold">
        {title}
      </h2>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">{help}</p>
      {children}
    </section>
  );
}

function Table({
  caption,
  head,
  children,
}: {
  caption: string;
  head: string[];
  children: ReactNode;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm [&_td]:py-1.5 [&_td]:pr-4 [&_th]:py-1.5 [&_th]:pr-4 [&_tbody_tr]:border-t [&_tbody_tr]:border-zinc-200 dark:[&_tbody_tr]:border-zinc-800">
        <caption className="sr-only">{caption}</caption>
        <thead className="text-zinc-600 dark:text-zinc-400">
          <tr>
            {head.map((h) => (
              <th key={h} scope="col" className="font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <div className="rounded-lg border border-zinc-200 bg-white px-4 py-3 dark:border-zinc-800 dark:bg-zinc-900">
      <dt className="text-sm text-zinc-600 dark:text-zinc-400">{label}</dt>
      <dd className="text-2xl font-semibold tabular-nums">{value}</dd>
      {hint && <dd className="text-xs text-zinc-500">{hint}</dd>}
    </div>
  );
}

function ScopeButton({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean;
  onClick: () => void;
  children: ReactNode;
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
