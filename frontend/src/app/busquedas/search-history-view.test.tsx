import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { SearchRun } from "@/lib/api/search";

import { SearchHistoryView } from "./search-history-view";

// Fictitious data only.
const run: SearchRun = {
  id: "33333333-3333-4333-8333-333333333333",
  trigger: "manual",
  mode: "incremental",
  status: "partial",
  created_at: "2026-12-20T10:00:00Z",
  started_at: "2026-12-20T10:00:01Z",
  finished_at: "2026-12-20T10:01:00Z",
  heartbeat_at: null,
  custom_from: null,
  custom_to: null,
  totals: { new_postings: 3, updated: 1 },
  error_summary: "1 fuente con errores",
  sources: [
    {
      source_key: "gh-ficticia",
      label: "Greenhouse · Ficticia",
      adapter: "greenhouse",
      attribution: null,
      status: "succeeded",
      window_start: "2026-12-19T10:00:00Z",
      window_end: "2026-12-20T10:00:00Z",
      started_at: null,
      finished_at: null,
      fetched: 10,
      out_of_window: 4,
      new_postings: 3,
      updated: 1,
      reposted: 0,
      duplicates: 2,
      discarded: 0,
      unconfirmed_date: 0,
      closed: 0,
      errors: 0,
      api_calls: 1,
      duration_ms: 1200,
      error: null,
    },
  ],
};

afterEach(() => vi.unstubAllGlobals());

describe("SearchHistoryView", () => {
  it("lists past searches with per-source metrics and a link to what they brought", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify([run])));
    vi.stubGlobal("fetch", fetchMock);
    render(<SearchHistoryView />);

    const summary = await screen.findByText(/3 nuevas · 1 actualizadas/);
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/search-runs?limit=100", expect.anything());
    expect(screen.getByText("Completada con errores en algunas fuentes")).toBeInTheDocument();

    fireEvent.click(summary);
    expect(screen.getByRole("rowheader", { name: "Greenhouse · Ficticia" })).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Ver las vacantes que trajo esta búsqueda" }),
    ).toHaveAttribute("href", `/vacantes?run=${run.id}`);
  });

  it("opens the HTML report and saves it under data/private", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) =>
      init?.method === "POST"
        ? new Response(
            JSON.stringify({
              filename: "busqueda-20261220-0700-33333333.html",
              path: "data/private/reports/busqueda-20261220-0700-33333333.html",
            }),
          )
        : new Response(JSON.stringify([run])),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<SearchHistoryView />);

    fireEvent.click(await screen.findByText(/3 nuevas · 1 actualizadas/));
    expect(screen.getByRole("link", { name: /Ver reporte HTML/ })).toHaveAttribute(
      "href",
      `/api/v1/reports/searches/${run.id}`,
    );
    fireEvent.click(screen.getByRole("button", { name: "Guardar reporte" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Guardado en data/private/reports/busqueda-20261220-0700-33333333.html",
    );
    expect(fetchMock).toHaveBeenCalledWith(
      `/api/v1/reports/searches/${run.id}`,
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("explains when there are no searches yet", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("[]")),
    );
    render(<SearchHistoryView />);
    expect(await screen.findByText("Todavía no hiciste ninguna búsqueda.")).toBeInTheDocument();
  });
});
