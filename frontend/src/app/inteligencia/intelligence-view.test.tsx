import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Intelligence } from "@/lib/api/intelligence";

import { IntelligenceView } from "./intelligence-view";

// Fictitious data only.
const data: Intelligence = {
  scope: "open",
  analyzed: 20,
  excluded: 0,
  unscored: 2,
  profile_versions: [3],
  skills: [
    { skill: "SQL", postings: 8, share: 0.4, must: 6, met: 8, partial: 0, unmet: 0, unknown: 0 },
    {
      skill: "Power BI",
      postings: 5,
      share: 0.25,
      must: 1,
      met: 0,
      partial: 1,
      unmet: 4,
      unknown: 0,
    },
  ],
  gaps: [{ label: "Power BI", category: "skill", postings: 4, must: 1 }],
  to_improve: [{ label: "Inglés B2", category: "language", postings: 10, must: 10 }],
  roles: [
    {
      role_family: "product",
      label: "Producto",
      postings: 6,
      avg_score: 71.25,
      max_score: 90,
      high: 3,
    },
    {
      role_family: "qa",
      label: "QA / Testing",
      postings: 1,
      avg_score: 50,
      max_score: 50,
      high: 0,
    },
  ],
  work_modes: [{ work_mode: "remote", postings: 15, share: 0.75, avg_score: 66, high: 4 }],
};

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
}

afterEach(() => vi.unstubAllGlobals());

describe("IntelligenceView", () => {
  it("states that it only describes the analyzed postings and shows each ranking", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => json(data)),
    );
    render(<IntelligenceView />);

    expect(await screen.findByRole("note")).toHaveTextContent(
      "Calculado sobre 20 vacantes analizadas con tu perfil v3. Describe esas vacantes, no el mercado laboral en general.",
    );

    const skills = screen.getByRole("table", { name: /Habilidades más pedidas/ });
    const sql = within(skills).getByRole("row", { name: /SQL/ });
    expect(sql).toHaveTextContent("8 (40 %)");
    expect(sql).toHaveTextContent("cumple 8");
    expect(within(skills).getByRole("row", { name: /Power BI/ })).toHaveTextContent(
      "en parte 1 · no 4",
    );

    const gaps = screen.getByRole("table", { name: "Requisitos que no cumplís" });
    expect(within(gaps).getByRole("row", { name: /Power BI/ })).toHaveTextContent("4 (20 %)");
    const partial = screen.getByRole("table", { name: "Requisitos que cumplís en parte" });
    expect(within(partial).getByRole("row", { name: /Inglés B2/ })).toHaveTextContent("Idioma");

    const roles = screen.getByRole("table", { name: "Compatibilidad por tipo de rol" });
    expect(within(roles).getByRole("row", { name: /Producto/ })).toHaveTextContent("71.3");
    expect(within(roles).getByRole("row", { name: /QA/ })).toHaveTextContent(
      "pocas: tomalo con cautela",
    );
    expect(screen.getByRole("row", { name: /Remoto/ })).toHaveTextContent("15 (75 %)");
  });

  it("switches the scope to every posting", async () => {
    const fetchMock = vi.fn(async () => json(data));
    vi.stubGlobal("fetch", fetchMock);
    render(<IntelligenceView />);

    await screen.findByRole("note");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/intelligence?scope=open&limit=15",
      expect.anything(),
    );
    fireEvent.click(screen.getByRole("button", { name: /Todas/ }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenLastCalledWith(
        "/api/v1/intelligence?scope=all&limit=15",
        expect.anything(),
      ),
    );
  });

  it("explains what to do when nothing has been analyzed yet", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json({
          ...data,
          analyzed: 0,
          skills: [],
          gaps: [],
          to_improve: [],
          roles: [],
          work_modes: [],
        }),
      ),
    );
    render(<IntelligenceView />);
    expect(await screen.findByText(/Todavía no hay vacantes analizadas/)).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
