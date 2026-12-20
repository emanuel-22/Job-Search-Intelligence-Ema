import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Source } from "@/lib/api/search";

import { SourcesView } from "./sources-view";

// Fictitious data only.
const board: Source = {
  key: "lever-ficticia",
  label: "Empresa Ficticia",
  kind: "snapshot",
  adapter: "lever",
  enabled: true,
  config: { board: "ficticia" },
  attribution: null,
  last_success_window_end: null,
  last_success_at: null,
  last_attempt_at: null,
  consecutive_failures: 0,
  last_error: null,
};

const portal: Source = {
  ...board,
  key: "getonbrd",
  label: "Get on Board",
  kind: "search",
  adapter: "getonbrd",
  config: { queries: ["analista funcional"] },
  attribution: "Vacantes de Get on Board (getonbrd.com).",
  consecutive_failures: 2,
  last_error: "www.getonbrd.com returned HTTP 503",
};

const manual: Source = { ...board, key: "manual", label: "Importación manual", kind: "import" };

function json(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("SourcesView", () => {
  it("groups sources, hides the manual import and shows errors and attributions", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json([manual, board, portal])));
    render(<SourcesView />);

    expect(await screen.findByText("Empresa Ficticia")).toBeInTheDocument();
    expect(screen.queryByText("Importación manual")).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Portales de empleo" })).toHaveTextContent(
      "Búsquedas: analista funcional.",
    );
    expect(screen.getByText(/Último error \(2 seguidos\)/)).toBeInTheDocument();
    expect(screen.getByText("Vacantes de Get on Board (getonbrd.com).")).toBeInTheDocument();
    expect(screen.getAllByText(/Nunca se buscó/)).toHaveLength(2);
  });

  it("offers the example sources when the list is empty", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json([manual]))
      .mockResolvedValueOnce(json([board]))
      .mockResolvedValueOnce(json([board]));
    vi.stubGlobal("fetch", fetchMock);
    render(<SourcesView />);

    fireEvent.click(await screen.findByRole("button", { name: "Cargar fuentes de ejemplo" }));
    expect(await screen.findByText("Empresa Ficticia")).toBeInTheDocument();
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/sources/seed-examples");
  });

  it("adds a board by careers URL and explains unsupported URLs", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === "POST"
        ? json({ detail: "unsupported careers URL: only Greenhouse..." }, 422)
        : json([board]),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<SourcesView />);

    fireEvent.change(await screen.findByLabelText("URL de la página de empleos"), {
      target: { value: "https://empresa-ficticia.example/empleos" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Agregar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("URL no soportada");
    const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === "POST")!;
    expect(JSON.parse(init!.body as string)).toEqual({
      careers_url: "https://empresa-ficticia.example/empleos",
    });
  });

  it("toggles, edits queries and suggests disabling a source that cannot be deleted", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => {
      if (init?.method === "DELETE") {
        return json({ detail: "source 'getonbrd' already found postings; disable it" }, 409);
      }
      if (init?.method === "PATCH") return json(portal);
      return json([portal]);
    });
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<SourcesView />);

    fireEvent.click(await screen.findByRole("checkbox", { name: "Habilitada" }));
    await waitFor(() => {
      const patch = fetchMock.mock.calls.find(([, i]) => i?.method === "PATCH");
      expect(JSON.parse(patch![1]!.body as string)).toEqual({ enabled: false });
    });

    fireEvent.click(screen.getByRole("button", { name: "Editar búsquedas" }));
    fireEvent.change(screen.getByLabelText("Términos de búsqueda (uno por línea)"), {
      target: { value: "analista funcional\n\n product owner " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar búsquedas" }));
    await waitFor(() => {
      const bodies = fetchMock.mock.calls
        .filter(([, i]) => i?.method === "PATCH")
        .map(([, i]) => JSON.parse(i!.body as string));
      expect(bodies).toContainEqual({ queries: ["analista funcional", "product owner"] });
    });

    fireEvent.click(screen.getByRole("button", { name: "Eliminar Get on Board" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Deshabilitala");
  });
});
