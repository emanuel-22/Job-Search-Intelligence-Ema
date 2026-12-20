import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Evaluation, EvaluateSummary, Score } from "@/lib/api/matching";
import type { DashboardSummary, Opportunity, OpportunityList } from "@/lib/api/opportunities";
import type { PostingSummary } from "@/lib/api/postings";

import { PostingsView } from "./postings-view";

// The search panel has its own tests (search-panel.test.tsx) and its own requests.
vi.mock("./search-panel", () => ({ SearchPanel: () => null }));

/**
 * A tiny stand-in for the Next.js router: the query string lives in a store, and
 * `router.replace` updates it, so the view re-renders as it would in the browser.
 */
const nav = vi.hoisted(() => {
  let search = "";
  const listeners = new Set<() => void>();
  return {
    get: () => search,
    set(next: string) {
      search = next;
      listeners.forEach((listener) => listener());
    },
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
});

vi.mock("next/navigation", async () => {
  const React = await import("react");
  return {
    usePathname: () => "/vacantes",
    useSearchParams: () => new URLSearchParams(React.useSyncExternalStore(nav.subscribe, nav.get)),
    useRouter: () => ({
      replace: (href: string) => nav.set(href.split("?")[1] ?? ""),
    }),
  };
});

// Fictitious data only.
const summary: PostingSummary = {
  id: "11111111-1111-4111-8111-111111111111",
  title: "Analista Funcional",
  company: "Empresa Ficticia",
  location: "Ciudad Ficticia",
  work_mode: "hybrid",
  seniority: "semi-senior",
  posted_at: "2026-12-15T12:00:00Z",
  reposted_at: null,
  first_discovered_at: "2026-12-19T12:00:00Z",
  date_confidence: "confirmed",
  status: "open",
  source_key: "manual",
  canonical_url: "https://boards.greenhouse.io/ficticia/jobs/1",
  salary_min: "2000",
  salary_max: "2500",
  salary_currency: "USD",
  salary_period: "monthly",
  discard_reason: null,
};

function score(id: string, value: number | null, priority: Score["priority"]): Score {
  return {
    posting_id: id,
    status: priority === "excluded" ? "excluded" : "completed",
    score: value,
    priority,
    recommendation: "consider",
    confidence: "medium",
    extractor: "rules",
    current: true,
  };
}

function page(items: Opportunity[], total = items.length): OpportunityList {
  return {
    items,
    total,
    counts: { active: total, unverified: 2, discarded: 0 },
    limit: 25,
    offset: 0,
  };
}

const dashboardSummary: DashboardSummary = {
  last_run: {
    id: "33333333-3333-4333-8333-333333333333",
    status: "succeeded",
    created_at: "2026-12-20T10:00:00Z",
    finished_at: "2026-12-20T10:01:00Z",
    new_postings: 4,
    open_by_priority: { high: 1, medium: 2 },
  },
  open_by_priority: { high: 3, medium: 5, low: 2, unscored: 1 },
  open_total: 11,
};

const evaluated: EvaluateSummary = {
  candidates: 1,
  evaluated: 1,
  current: 0,
  excluded: 0,
  discarded: 0,
  restored: 0,
  kept_by_user: 0,
  profile_version: 3,
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

type Handler = (url: string, init?: RequestInit) => Response;

/** A fetch stub that answers by URL prefix; unknown requests fail the test loudly. */
function routes(handlers: Record<string, Handler | unknown>) {
  return vi.fn(async (url: string, init?: RequestInit) => {
    const key = Object.keys(handlers)
      .sort((a, b) => b.length - a.length)
      .find((prefix) => url.startsWith(prefix));
    if (!key) throw new Error(`unexpected request ${url}`);
    const handler = handlers[key];
    return typeof handler === "function" ? (handler as Handler)(url, init) : json(handler);
  });
}

const baseRoutes = (list: OpportunityList) => ({
  "/api/v1/opportunities/summary": dashboardSummary,
  "/api/v1/opportunities": list,
  "/api/v1/matching/evaluate": evaluated,
  "/api/v1/sources": [],
});

/** The opportunity list requests made so far, as parsed query strings. */
function listRequests(fetchMock: ReturnType<typeof routes>) {
  return fetchMock.mock.calls
    .map(([url]) => url as string)
    .filter((url) => url.startsWith("/api/v1/opportunities?"))
    .map((url) => new URLSearchParams(url.split("?")[1]));
}

beforeEach(() => nav.set(""));
afterEach(() => vi.unstubAllGlobals());

describe("PostingsView", () => {
  it("lists opportunities with score, tab counts, salary and date confidence", async () => {
    const fetchMock = routes(
      baseRoutes(
        page([
          {
            posting: summary,
            evaluation: score(summary.id, 81.6, "high"),
            application_status: "new",
          },
        ]),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    expect(await screen.findByText("Analista Funcional")).toBeInTheDocument();
    expect(screen.getByText("82/100")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Vacantes (1)" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: "Fecha no verificada (2)" })).toBeInTheDocument();
    expect(screen.getByText(/USD 2\.000 – 2\.500 \/ mes/)).toBeInTheDocument();
    expect(screen.getByText(/Fecha confirmada/)).toBeInTheDocument();
    expect(listRequests(fetchMock)[0].toString()).toBe("view=active&sort=recent&limit=25&offset=0");
  });

  it("moves between tabs with the keyboard and keeps the tab in the URL", async () => {
    const fetchMock = routes(baseRoutes(page([])));
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    const active = await screen.findByRole("tab", { name: /^Vacantes/ });
    expect(active).toHaveAttribute("tabindex", "0");
    expect(screen.getByRole("tab", { name: /Fecha no verificada/ })).toHaveAttribute(
      "tabindex",
      "-1",
    );

    fireEvent.keyDown(active, { key: "ArrowRight" });
    expect(nav.get()).toBe("view=unverified");
    await waitFor(() =>
      expect(screen.getByRole("tab", { name: /Fecha no verificada/ })).toHaveFocus(),
    );
    await waitFor(() => expect(listRequests(fetchMock).at(-1)?.get("view")).toBe("unverified"));

    fireEvent.keyDown(screen.getByRole("tab", { name: /Fecha no verificada/ }), { key: "End" });
    expect(nav.get()).toBe("view=discarded");
  });

  it("applies filters to the request and the URL, and clears them", async () => {
    const fetchMock = routes(baseRoutes(page([])));
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    const filters = within(await screen.findByRole("region", { name: "Filtros" }));
    fireEvent.click(filters.getByRole("checkbox", { name: "Híbrido" }));
    fireEvent.click(filters.getByRole("checkbox", { name: "Alta" }));
    fireEvent.change(filters.getByLabelText("Compatibilidad mínima"), { target: { value: "70" } });
    fireEvent.change(filters.getByLabelText("Buscar por puesto o empresa"), {
      target: { value: " analista " },
    });
    fireEvent.click(filters.getByRole("button", { name: "Buscar" }));

    expect(nav.get()).toBe("q=analista&work_mode=hybrid&priority=high&min_score=70");
    await waitFor(() => {
      const last = listRequests(fetchMock).at(-1)!;
      expect(last.getAll("work_mode")).toEqual(["hybrid"]);
      expect(last.getAll("priority")).toEqual(["high"]);
      expect(last.get("min_score")).toBe("70");
      expect(last.get("q")).toBe("analista");
    });

    fireEvent.click(filters.getByRole("button", { name: "Limpiar filtros (4)" }));
    expect(nav.get()).toBe("");
  });

  it("restores the state from the URL on load", async () => {
    nav.set("priority=high&sort=fit&page=2");
    const fetchMock = routes(baseRoutes(page([], 60)));
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    expect(await screen.findByText("Página 2 de 3")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Alta" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Mayor compatibilidad" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    const first = listRequests(fetchMock)[0];
    expect(first.get("sort")).toBe("fit");
    expect(first.get("offset")).toBe("25");
  });

  it("pages through the results", async () => {
    const fetchMock = routes(
      baseRoutes(page([{ posting: summary, evaluation: null, application_status: "new" }], 60)),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    expect(await screen.findByText("Mostrando 1–25 de 60")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Anterior" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(nav.get()).toBe("page=2");
    await waitFor(() => expect(listRequests(fetchMock).at(-1)?.get("offset")).toBe("25"));
  });

  it("summarizes the last search and filters by it", async () => {
    const fetchMock = routes(baseRoutes(page([])));
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    expect(await screen.findByText("Vacantes abiertas: 11")).toBeInTheDocument();
    expect(screen.getByText(/siguen abiertas 3, 1 con prioridad alta/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Ver las vacantes de esa búsqueda" }));
    expect(nav.get()).toBe(`run=${dashboardSummary.last_run!.id}`);
    expect(await screen.findByText(/Traídas por la búsqueda del/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Alta: 3/ }));
    expect(nav.get()).toBe("priority=high");
  });

  it("imports pasted text, omitting empty optional fields, and reports the outcome", async () => {
    const fetchMock = routes({
      "/api/v1/postings/import": () =>
        json(
          {
            posting_id: summary.id,
            outcome: "unchanged",
            matched_by: "link",
            discard_reason: null,
            title: "Analista Funcional",
          },
          201,
        ),
      ...baseRoutes(page([{ posting: summary, evaluation: null, application_status: "new" }])),
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    fireEvent.change(await screen.findByLabelText("Texto de la vacante"), {
      target: { value: "Buscamos Analista Funcional…" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Importar" }));

    expect(await screen.findByText(/se registró como duplicada/)).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([url]) => url === "/api/v1/postings/import");
    const init = call?.[1] as RequestInit;
    expect(JSON.parse(init.body as string)).toEqual({ text: "Buscamos Analista Funcional…" });
  });

  it("asks for content before importing", async () => {
    vi.stubGlobal("fetch", routes(baseRoutes(page([]))));
    render(<PostingsView />);

    fireEvent.click(await screen.findByRole("button", { name: "Importar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Pegá el texto/);
  });

  it("shows every minimum field and the score breakdown in the detail", async () => {
    const evaluation: Evaluation = {
      ...score(summary.id, 72.5, "medium"),
      base_score: 64.5,
      role_family: "business_analysis",
      role_label: "Análisis funcional / de negocio",
      recommended_cv: { key: "ba", label: "CV Analista" },
      cv_reason: "Coincide con el rol.",
      rationale: "Compatibilidad estimada 72.5/100 (confianza media).",
      posting_language: "spanish",
      sections_found: true,
      exclusions: [],
      adjustments: [{ key: "role_match", label: "Rol objetivo", points: 5 }],
      transferable: [],
      gaps: ["Power BI"],
      requirements: [
        {
          position: 0,
          text: "Jira",
          kind: "must",
          category: "skill",
          skill: "Jira",
          quote: "Experiencia con Jira",
          verdict: "met",
          evidence: [{ key: "exp-a", label: "Analista (2021–actual)" }],
          note: null,
          implicit: false,
          degraded: false,
        },
      ],
      evaluated_at: "2026-12-20T12:00:00Z",
      profile_version: 3,
      scoring_version: 1,
      current: true,
    };
    vi.stubGlobal(
      "fetch",
      routes({
        [`/api/v1/postings/${summary.id}`]: {
          ...summary,
          description: "Texto",
          employment_type: "Tiempo completo",
          apply_channel: "email",
          apply_url: "https://ficticia.example/postular",
          apply_email: "rrhh@ficticia.example",
          source_updated_at: null,
          last_seen_at: "2026-12-19T12:00:00Z",
          closed_at: null,
          date_source: "api_field",
          link_status: "ok",
          sightings: [
            {
              id: "s1",
              source_key: "gh-ficticia",
              source_label: "Greenhouse · Ficticia",
              source_url: null,
              seen_at: "2026-12-19T12:00:00Z",
              change: "new",
              matched_by: null,
            },
          ],
          discards: [],
        },
        [`/api/v1/matching/postings/${summary.id}`]: evaluation,
        [`/api/v1/applications/${summary.id}`]: {
          posting_id: summary.id,
          status: "new",
          applied_at: null,
          cv_used_key: null,
          updated_at: null,
          allowed_next: ["no_application", "applied_pending"],
          events: [],
        },
        "/api/v1/profile": () => json({ detail: "no profile" }, 404),
        ...baseRoutes(
          page([
            {
              posting: summary,
              evaluation: score(summary.id, 72.5, "medium"),
              application_status: "new",
            },
          ]),
        ),
      }),
    );
    render(<PostingsView />);

    fireEvent.click(await screen.findByRole("button", { name: /Analista Funcional/ }));
    expect(await screen.findByText(/\+5 · Rol objetivo/)).toBeInTheDocument();
    expect(screen.getByText("Analista (2021–actual)")).toBeInTheDocument();
    expect(screen.getByText(/CV sugerido:/).parentElement).toHaveTextContent("CV Analista");
    expect(screen.getByText(/no una probabilidad de contratación/)).toBeInTheDocument();

    const field = (label: string) => screen.getByText(label, { selector: "dt" }).nextSibling;
    expect(field("Empresa")).toHaveTextContent("Empresa Ficticia");
    expect(field("Fuente")).toHaveTextContent("Greenhouse · Ficticia");
    expect(field("Canal de postulación")).toHaveTextContent("Correo electrónico");
    expect(field("Correo publicado")).toHaveTextContent("rrhh@ficticia.example");
    expect(field("Enlace de postulación")).toHaveTextContent("https://ficticia.example/postular");
    expect(field("Enlace original")).toHaveTextContent(summary.canonical_url!);
    expect(field("Fecha de publicación")).toHaveTextContent(/informada por la fuente/);
    expect(await screen.findByRole("heading", { name: "Candidatura: Nueva" })).toBeInTheDocument();
  });

  it("filters by candidacy status and links the CSV export to the same filters", async () => {
    nav.set("application=applied_pending&sort=fit");
    const fetchMock = routes(
      baseRoutes(
        page([
          {
            posting: summary,
            evaluation: score(summary.id, 70, "medium"),
            application_status: "applied_pending",
          },
        ]),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    expect(await screen.findByText("Candidatura: Postulada/Pendiente")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Postulada/Pendiente" })).toBeChecked();
    expect(listRequests(fetchMock)[0].getAll("application")).toEqual(["applied_pending"]);
    const link = screen.getByRole("link", { name: "Exportar CSV (1)" });
    expect(link).toHaveAttribute(
      "href",
      "/api/v1/opportunities/export.csv?view=active&sort=fit&application=applied_pending",
    );
  });

  it("explains in Spanish that a profile is needed to evaluate", async () => {
    vi.stubGlobal(
      "fetch",
      routes({
        ...baseRoutes(page([])),
        "/api/v1/matching/evaluate": () =>
          json({ detail: "a profile is required to evaluate postings" }, 409),
      }),
    );
    render(<PostingsView />);
    expect(await screen.findByRole("status")).toHaveTextContent(/Cargá tu perfil/);
  });
});
