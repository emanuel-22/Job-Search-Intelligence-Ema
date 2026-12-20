import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ApplicationList } from "@/lib/api/applications";

import { ApplicationsView } from "./applications-view";

// Fictitious data only.
const list: ApplicationList = {
  items: [
    {
      posting: {
        id: "11111111-1111-4111-8111-111111111111",
        title: "Analista Funcional",
        company: "Empresa Ficticia",
        location: null,
        work_mode: "remote",
        seniority: null,
        posted_at: null,
        reposted_at: null,
        first_discovered_at: "2026-12-19T12:00:00Z",
        date_confidence: "confirmed",
        status: "open",
        source_key: "manual",
        canonical_url: null,
        salary_min: null,
        salary_max: null,
        salary_currency: null,
        salary_period: null,
        discard_reason: null,
      },
      application: {
        posting_id: "11111111-1111-4111-8111-111111111111",
        status: "interviewing",
        applied_at: "2026-12-18T15:00:00Z",
        cv_used_key: null,
        updated_at: "2026-12-20T12:00:00Z",
        allowed_next: ["offer_received", "rejected", "closed"],
        events: [],
      },
    },
  ],
  counts: { interviewing: 1, applied_pending: 2 },
};

afterEach(() => vi.unstubAllGlobals());

describe("ApplicationsView", () => {
  it("lists candidacies with counts and filters by status", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(list)));
    vi.stubGlobal("fetch", fetchMock);
    render(<ApplicationsView />);

    expect(await screen.findByText("Analista Funcional")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Todas (3)" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByText(/Postulada el/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "En entrevista (1)" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenLastCalledWith(
        "/api/v1/applications?status=interviewing",
        expect.anything(),
      ),
    );
  });
});
