import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AssistedPanel } from "./assisted-panel";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("AssistedPanel", () => {
  it("generates a package and imports the assistant's answer", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        json({
          package_version: "assisted-1",
          profile_version: 3,
          posting_ids: ["11111111-1111-4111-8111-111111111111"],
          prompt: "Sos un analista… (paquete ficticio)",
        }),
      )
      .mockResolvedValueOnce(json({ imported: [{}], degraded: 2, rejected: [] }));
    vi.stubGlobal("fetch", fetchMock);
    const onImported = vi.fn().mockResolvedValue(undefined);
    render(<AssistedPanel onImported={onImported} />);

    fireEvent.click(screen.getByRole("button", { name: "Generar paquete" }));
    expect(await screen.findByLabelText("Paquete de evaluación")).toHaveValue(
      "Sos un analista… (paquete ficticio)",
    );
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ limit: 5 });

    fireEvent.change(screen.getByLabelText("Asistente usado"), { target: { value: "gemini" } });
    fireEvent.change(screen.getByLabelText("Respuesta del asistente (JSON)"), {
      target: { value: '{"evaluations": []}' },
    });
    fireEvent.click(screen.getByRole("button", { name: "Importar respuesta" }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      /Importadas 1 evaluación\(es\)\. Requisitos corregidos por validación: 2/,
    );
    const [url, init] = fetchMock.mock.calls[1];
    expect(url).toBe("/api/v1/matching/assisted/import");
    expect(JSON.parse(init.body)).toEqual({ tool: "gemini", response: '{"evaluations": []}' });
    expect(onImported).toHaveBeenCalled();
  });

  it("shows known backend errors in Spanish", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(json({ detail: "there are no postings to export" }, 409)),
    );
    render(<AssistedPanel onImported={vi.fn()} />);

    fireEvent.click(screen.getByRole("button", { name: "Generar paquete" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/No hay vacantes evaluadas/);
  });
});
