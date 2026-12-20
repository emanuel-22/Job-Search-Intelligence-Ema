import { describe, expect, it } from "vitest";

import { DEFAULT_STATE, activeFilterCount, parseListState, serializeListState } from "./url-state";

describe("list state in the URL", () => {
  it("defaults to a clean state and a clean URL", () => {
    const state = parseListState(new URLSearchParams(""));
    expect(state).toEqual(DEFAULT_STATE);
    expect(serializeListState(state)).toBe("");
  });

  it("round-trips every filter", () => {
    const state = {
      ...DEFAULT_STATE,
      view: "unverified" as const,
      sort: "fit" as const,
      page: 3,
      q: "analista",
      work_mode: ["remote" as const, "hybrid" as const],
      priority: ["high" as const, "unscored" as const],
      min_score: 70,
      source: "greenhouse-ficticia",
      run: "33333333-3333-4333-8333-333333333333",
      application: ["new" as const, "interviewing" as const],
    };
    expect(parseListState(new URLSearchParams(serializeListState(state)))).toEqual(state);
    expect(activeFilterCount(state)).toBe(10);
  });

  it("ignores invalid or unknown values instead of failing", () => {
    const state = parseListState(
      new URLSearchParams(
        "view=nope&sort=x&page=-2&min_score=150&work_mode=remote&work_mode=moon&priority=top&application=hired",
      ),
    );
    expect(state).toEqual({ ...DEFAULT_STATE, work_mode: ["remote"] });
  });
});
