import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Application } from "@/lib/api/applications";

import { ApplicationPanel } from "./application-panel";

// Fictitious data only.
const POSTING = "11111111-1111-4111-8111-111111111111";

const fresh: Application = {
  posting_id: POSTING,
  status: "new",
  applied_at: null,
  cv_used_key: null,
  updated_at: null,
  allowed_next: [
    "no_application",
    "availability_pending",
    "applied_pending",
    "discarded",
    "closed",
  ],
  events: [],
};

const applied: Application = {
  ...fresh,
  status: "applied_pending",
  applied_at: "2026-12-18T15:00:00Z",
  cv_used_key: "cv-funcional",
  updated_at: "2026-12-20T12:00:00Z",
  allowed_next: ["interviewing", "offer_received", "rejected", "closed"],
  events: [
    {
      position: 1,
      kind: "change",
      from_status: "new",
      to_status: "applied_pending",
      note: "Por el portal",
      occurred_at: "2026-12-18T15:00:00Z",
      recorded_at: "2026-12-20T12:00:00Z",
    },
  ],
};

const profile = {
  cv_documents: [{ key: "cv-funcional", label: "CV Funcional", language: "es", focus_tags: [] }],
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function stub(initial: Application, onPost: (body: Record<string, unknown>) => Response) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/api/v1/profile") return json(profile);
    if (init?.method === "POST") return onPost(JSON.parse(init.body as string));
    return json(initial);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("ApplicationPanel", () => {
  it("records an application with its date and CV, and shows the history", async () => {
    let sent: Record<string, unknown> = {};
    stub(fresh, (body) => {
      sent = body;
      return json(applied);
    });
    const onChanged = vi.fn();
    render(<ApplicationPanel postingId={POSTING} onChanged={onChanged} />);

    expect(await screen.findByRole("heading", { name: "Candidatura: Nueva" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Registrar"), { target: { value: "applied_pending" } });
    fireEvent.change(screen.getByLabelText(/Fecha/), { target: { value: "2026-12-18" } });
    fireEvent.change(await screen.findByLabelText("CV usado"), {
      target: { value: "cv-funcional" },
    });
    fireEvent.change(screen.getByLabelText(/Nota/), { target: { value: "Por el portal" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Estado actualizado: Postulada/Pendiente.")).toBeInTheDocument();
    expect(sent).toMatchObject({
      status: "applied_pending",
      cv_key: "cv-funcional",
      note: "Por el portal",
      correction: false,
    });
    expect(new Date(sent.occurred_at as string).getDate()).toBe(18);
    expect(onChanged).toHaveBeenCalledWith(applied);
    expect(screen.getByText(/CV usado: CV Funcional/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Historial (1)"));
    expect(screen.getByText(/Nueva → Postulada\/Pendiente/)).toBeInTheDocument();
  });

  it("offers only the allowed moves, unless it is a correction", async () => {
    stub(applied, () => json(applied));
    render(<ApplicationPanel postingId={POSTING} />);

    const select = await screen.findByLabelText("Registrar");
    const values = () => Array.from((select as HTMLSelectElement).options).map((o) => o.value);
    expect(values()).toEqual([
      "",
      "interviewing",
      "offer_received",
      "rejected",
      "closed",
      "applied_pending", // "solo una nota"
    ]);

    fireEvent.click(screen.getByRole("checkbox", { name: /Corregir un error/ }));
    expect(values()).toContain("no_application");
    expect(values()).not.toContain("new");
  });

  it("requires a note to keep the same status and shows server errors", async () => {
    stub(applied, () => json({ detail: "No se puede pasar de «X» a «Y»." }, 422));
    render(<ApplicationPanel postingId={POSTING} />);

    fireEvent.change(await screen.findByLabelText("Registrar"), {
      target: { value: "applied_pending" },
    });
    expect(screen.getByLabelText(/Nota/)).toBeRequired();

    fireEvent.change(screen.getByLabelText("Registrar"), { target: { value: "rejected" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("No se puede pasar de «X» a «Y»."),
    );
  });
});
