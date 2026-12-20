import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { RunSource, SearchRun } from "@/lib/api/search";

import { POLL_MS, SearchPanel } from "./search-panel";

// Fictitious data only.
const source: RunSource = {
  source_key: "greenhouse-ficticia",
  label: "Empresa Ficticia",
  adapter: "greenhouse",
  attribution: null,
  status: "running",
  window_start: "2026-12-12T15:00:00Z",
  window_end: "2026-12-19T15:00:00Z",
  started_at: "2026-12-19T15:00:00Z",
  finished_at: null,
  fetched: 0,
  out_of_window: 0,
  new_postings: 0,
  updated: 0,
  reposted: 0,
  duplicates: 0,
  discarded: 0,
  unconfirmed_date: 0,
  closed: 0,
  errors: 0,
  api_calls: 0,
  duration_ms: null,
  error: null,
};

function run(overrides: Partial<SearchRun> = {}): SearchRun {
  return {
    id: "22222222-2222-4222-8222-222222222222",
    trigger: "manual",
    mode: "incremental",
    status: "running",
    created_at: "2026-12-19T15:00:00Z",
    started_at: "2026-12-19T15:00:00Z",
    finished_at: null,
    heartbeat_at: "2026-12-19T15:00:00Z",
    custom_from: null,
    custom_to: null,
    totals: {},
    error_summary: null,
    sources: [source],
    ...overrides,
  };
}

const finished = run({
  status: "succeeded",
  finished_at: "2026-12-19T15:01:00Z",
  totals: { new_postings: 3, updated: 1 },
  sources: [
    { ...source, status: "succeeded", new_postings: 3, updated: 1, duration_ms: 1200 },
    {
      ...source,
      source_key: "remotive",
      label: "Remotive",
      status: "skipped",
      error: "consulted less than 6 h ago (source limit)",
    },
  ],
});

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("SearchPanel", () => {
  it("starts a search, polls until it ends and reloads the postings", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.startsWith("/api/v1/search-runs?")) return json([]);
      if (init?.method === "POST") return json(run(), 202);
      return json(finished);
    });
    vi.stubGlobal("fetch", fetchMock);
    const onFinished = vi.fn();
    render(<SearchPanel onFinished={onFinished} />);

    fireEvent.click(await screen.findByRole("button", { name: "Buscar nuevas oportunidades" }));
    expect(await screen.findByRole("button", { name: "Buscando…" })).toBeDisabled();
    const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === "POST")!;
    expect(JSON.parse(init!.body as string)).toEqual({});

    await act(async () => {
      await vi.advanceTimersByTimeAsync(POLL_MS);
    });
    expect(await screen.findByText(/Búsqueda completada/)).toBeInTheDocument();
    expect(screen.getByText(/se consultó hace menos de 6 h/)).toBeInTheDocument();
    expect(screen.getByText("1,2 s")).toBeInTheDocument();
    await waitFor(() => expect(onFinished).toHaveBeenCalledOnce());
  });

  it("follows the active search when another one is already running", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => {
      if (init?.method === "POST") return json({ detail: "a search is already running" }, 409);
      return json([finished]);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<SearchPanel onFinished={vi.fn()} />);

    fireEvent.click(await screen.findByRole("button", { name: "Buscar nuevas oportunidades" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ya hay una búsqueda en curso");
  });

  it("explains in Spanish when there are no enabled sources", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === "POST"
        ? json({ detail: "there are no enabled sources: add one" }, 422)
        : json([]),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<SearchPanel onFinished={vi.fn()} />);

    fireEvent.click(await screen.findByRole("button", { name: "Buscar nuevas oportunidades" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No hay fuentes habilitadas.");
    expect(screen.getByRole("link", { name: "Ir a Fuentes" })).toHaveAttribute("href", "/fuentes");
  });

  it("sends a custom period", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === "POST" ? json(finished, 202) : json([]),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<SearchPanel onFinished={vi.fn()} />);

    fireEvent.change(await screen.findByLabelText("Desde"), { target: { value: "2026-12-01" } });
    fireEvent.change(screen.getByLabelText("Hasta"), { target: { value: "2026-12-10" } });
    fireEvent.click(screen.getByRole("button", { name: "Buscar en este período" }));

    await waitFor(() => {
      const post = fetchMock.mock.calls.find(([, i]) => i?.method === "POST");
      expect(JSON.parse(post![1]!.body as string)).toEqual({
        mode: "custom",
        date_from: "2026-12-01",
        date_to: "2026-12-10",
      });
    });
  });
});
