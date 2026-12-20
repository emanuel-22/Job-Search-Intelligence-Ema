import { afterEach, describe, expect, it, vi } from "vitest";

import { backendUrl } from "./backend-url";

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("backendUrl", () => {
  it("forwards versioned API paths to the configured backend", () => {
    vi.stubEnv("BACKEND_INTERNAL_URL", "http://backend:8000");
    expect(backendUrl(["v1", "profile", "sources"], "?a=1")?.toString()).toBe(
      "http://backend:8000/api/v1/profile/sources?a=1",
    );
  });

  it("rejects anything outside /api/v1", () => {
    expect(backendUrl(["health"], "")).toBeNull();
    expect(backendUrl(["v1", "..", "docs"], "")).toBeNull();
  });

  it("encodes path segments so they cannot escape the API prefix", () => {
    vi.stubEnv("BACKEND_INTERNAL_URL", "http://backend:8000");
    expect(backendUrl(["v1", "profile", "sources", "a/b"], "")?.pathname).toBe(
      "/api/v1/profile/sources/a%2Fb",
    );
  });
});
