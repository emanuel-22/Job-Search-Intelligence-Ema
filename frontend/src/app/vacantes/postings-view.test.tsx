import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Evaluation, EvaluateSummary, Score } from "@/lib/api/matching";
import type { PostingList, PostingSummary } from "@/lib/api/postings";

import { PostingsView } from "./postings-view";

// The search panel has its own tests (search-panel.test.tsx) and its own requests.
vi.mock("./search-panel", () => ({ SearchPanel: () => null }));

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

function list(items: PostingSummary[]): PostingList {
  return {
    items,
    total: items.length,
    counts: { active: items.length, unverified: 2, discarded: 0 },
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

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

type Handler = (url: string, init?: RequestInit) => Response;

/** A fetch stub that answers by URL; unknown requests fail the test loudly. */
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

const matchingRoutes = (scores: Score[] = []) => ({
  "/api/v1/matching/evaluate": evaluated,
  "/api/v1/matching/scores": scores,
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("PostingsView", () => {
  it("lists postings with tab counts, salary and date confidence", async () => {
    vi.stubGlobal("fetch", routes({ "/api/v1/postings": list([summary]), ...matchingRoutes() }));
    render(<PostingsView />);

    expect(await screen.findByText("Analista Funcional")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Vacantes (1)" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: "Fecha no verificada (2)" })).toBeInTheDocument();
    expect(screen.getByText(/USD 2\.000 – 2\.500 \/ mes/)).toBeInTheDocument();
    expect(screen.getByText(/Fecha confirmada/)).toBeInTheDocument();
  });

  it("requests the selected tab", async () => {
    const fetchMock = routes({ "/api/v1/postings": list([]), ...matchingRoutes() });
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    fireEvent.click(await screen.findByRole("tab", { name: /Fecha no verificada/ }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith("/api/v1/postings?view=unverified", expect.anything()),
    );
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
      "/api/v1/postings": list([summary]),
      ...matchingRoutes(),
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
    vi.stubGlobal("fetch", routes({ "/api/v1/postings": list([]), ...matchingRoutes() }));
    render(<PostingsView />);

    fireEvent.click(await screen.findByRole("button", { name: "Importar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Pegá el texto/);
  });

  it("shows score badges and sorts by estimated compatibility", async () => {
    const other = { ...summary, id: "22222222-2222-4222-8222-222222222222", title: "Tester" };
    vi.stubGlobal(
      "fetch",
      routes({
        "/api/v1/postings": list([summary, other]),
        ...matchingRoutes([score(summary.id, 48, "low"), score(other.id, 81.6, "high")]),
      }),
    );
    render(<PostingsView />);

    expect(await screen.findByText("82/100")).toBeInTheDocument();
    expect(await screen.findByRole("status")).toHaveTextContent(/Se evaluaron 1 vacante/);
    const titles = () =>
      screen.getAllByRole("button", { expanded: false }).map((b) => b.textContent ?? "");
    expect(titles()[0]).toMatch(/Analista Funcional/);

    fireEvent.click(screen.getByRole("button", { name: "Mayor compatibilidad" }));
    expect(titles()[0]).toMatch(/Tester/);
  });

  it("explains the evaluation in the detail panel", async () => {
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
          employment_type: null,
          apply_channel: "external_url",
          apply_url: null,
          apply_email: null,
          source_updated_at: null,
          last_seen_at: "2026-12-19T12:00:00Z",
          closed_at: null,
          date_source: "api_field",
          link_status: "ok",
          sightings: [],
          discards: [],
        },
        "/api/v1/postings": list([summary]),
        [`/api/v1/matching/postings/${summary.id}`]: evaluation,
        ...matchingRoutes([score(summary.id, 72.5, "medium")]),
      }),
    );
    render(<PostingsView />);

    fireEvent.click(await screen.findByRole("button", { name: /Analista Funcional/ }));
    expect(await screen.findByText("72.5/100")).toBeInTheDocument();
    expect(screen.getByText(/\+5 · Rol objetivo/)).toBeInTheDocument();
    expect(screen.getByText("Analista (2021–actual)")).toBeInTheDocument();
    expect(screen.getByText(/CV sugerido:/).parentElement).toHaveTextContent("CV Analista");
    expect(screen.getByText(/no una probabilidad de contratación/)).toBeInTheDocument();
  });

  it("explains in Spanish that a profile is needed to evaluate", async () => {
    vi.stubGlobal(
      "fetch",
      routes({
        "/api/v1/postings": list([]),
        "/api/v1/matching/evaluate": () =>
          json({ detail: "a profile is required to evaluate postings" }, 409),
        "/api/v1/matching/scores": [],
      }),
    );
    render(<PostingsView />);
    expect(await screen.findByRole("status")).toHaveTextContent(/Cargá tu perfil/);
  });
});
