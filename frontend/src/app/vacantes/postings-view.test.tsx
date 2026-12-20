import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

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

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("PostingsView", () => {
  it("lists postings with tab counts, salary and date confidence", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(list([summary]))));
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
    const fetchMock = vi.fn().mockResolvedValue(json(list([])));
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    fireEvent.click(await screen.findByRole("tab", { name: /Fecha no verificada/ }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenLastCalledWith(
        "/api/v1/postings?view=unverified",
        expect.anything(),
      ),
    );
  });

  it("imports pasted text, omitting empty optional fields, and reports the outcome", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(list([])))
      .mockResolvedValueOnce(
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
      )
      .mockResolvedValueOnce(json(list([summary])));
    vi.stubGlobal("fetch", fetchMock);
    render(<PostingsView />);

    fireEvent.change(await screen.findByLabelText("Texto de la vacante"), {
      target: { value: "Buscamos Analista Funcional…" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Importar" }));

    expect(await screen.findByRole("status")).toHaveTextContent(/se registró como duplicada/);
    const [url, init] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(url).toBe("/api/v1/postings/import");
    expect(JSON.parse(init.body as string)).toEqual({ text: "Buscamos Analista Funcional…" });
  });

  it("asks for content before importing", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(list([]))));
    render(<PostingsView />);

    fireEvent.click(await screen.findByRole("button", { name: "Importar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Pegá el texto/);
  });
});
