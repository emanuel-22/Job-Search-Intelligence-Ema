import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Profile } from "@/lib/api/profile";

import { ProfileView } from "./profile-view";

// Fictitious data only (CLAUDE.md): never real personal information in tests.
const profile: Profile = {
  version: 3,
  updated_at: "2026-01-10T12:00:00Z",
  document: {
    schema_version: 1,
    basics: {
      full_name: "Ana Ejemplo",
      headline: "Backend developer",
      summary: null,
      location: "Ciudad Ficticia",
      email: "ana@example.com",
      phone: null,
      website_url: null,
      linkedin_url: null,
    },
    experience: [
      {
        key: "acme-dev",
        company: "Acme",
        role: "Developer",
        location: null,
        work_mode: "remote",
        start: "2024-01",
        end: null,
        is_current: true,
        description: null,
        achievements: [],
        skills: ["Python"],
        source_keys: [],
      },
    ],
    education: [],
    certifications: [],
    languages: [{ name: "Inglés", level: "unknown", notes: "Intermedio" }],
    skills: [{ name: "Python", category: "technical", level: null, evidence: ["acme-dev"] }],
    preferences: {
      target_roles: ["Backend Engineer"],
      seniority: [],
      work_modes: [],
      allowed_locations: [],
      relocation: null,
      min_salary: "1000000",
      target_salary: null,
      salary_currency: "ARS",
      salary_period: "monthly",
      alternative_min_salaries: [{ amount: "1500", currency: "USD", period: "monthly" }],
      excluded_companies: [],
      excluded_keywords: [],
      north_star: null,
    },
    review_notes: ["Confirmar fechas"],
  },
  sources: [
    {
      key: "web",
      kind: "website",
      label: "Sitio web",
      url: "https://example.com/",
      file_path: null,
      notes: null,
    },
  ],
  cv_documents: [],
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ProfileView", () => {
  it("renders the profile sections from the API", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(profile)));
    render(<ProfileView />);

    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Ana Ejemplo");
    expect(screen.getByText("Perfil profesional · versión 3")).toBeInTheDocument();
    expect(screen.getByText("Confirmar fechas")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "https://example.com/" })).toBeInTheDocument();
    expect(screen.getByText(/Intermedio/)).toBeInTheDocument();
    const seniority = screen.getByText("Seniority", { selector: "dt" });
    expect(seniority.nextElementSibling).toHaveTextContent("Sin definir");
    const salary = screen.getByText("Salario mínimo", { selector: "dt" });
    expect(salary.nextElementSibling).toHaveTextContent(
      "ARS 1.000.000 mensual o USD 1.500 mensual",
    );
  });

  it("shows import instructions when there is no profile yet", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ detail: "Profile not found" }, 404)),
    );
    render(<ProfileView />);

    expect(await screen.findByText(/Todavía no hay un perfil cargado/)).toBeInTheDocument();
  });

  it("adds a link source with a key derived from its name, then reloads", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(profile))
      .mockResolvedValueOnce(jsonResponse({}, 201))
      .mockResolvedValueOnce(jsonResponse(profile));
    vi.stubGlobal("fetch", fetchMock);
    render(<ProfileView />);
    await screen.findByRole("heading", { level: 1 });

    fireEvent.change(screen.getByLabelText("Nombre"), { target: { value: "Perfil de GitHub" } });
    fireEvent.change(screen.getByLabelText("URL"), {
      target: { value: "https://github.com/ejemplo" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Agregar" }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    const [url, init] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(url).toBe("/api/v1/profile/sources");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      key: "perfil-de-github",
      kind: "website",
      label: "Perfil de GitHub",
      url: "https://github.com/ejemplo",
    });
  });

  it("explains why a referenced source cannot be removed", async () => {
    vi.stubGlobal("confirm", () => true);
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(jsonResponse(profile))
        .mockResolvedValueOnce(jsonResponse({ detail: "Source is referenced" }, 409)),
    );
    render(<ProfileView />);

    fireEvent.click(await screen.findByRole("button", { name: "Quitar Sitio web" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/hay datos del perfil que la citan/);
  });
});
