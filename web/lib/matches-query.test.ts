import { describe, expect, it } from "vitest";

import { parseMatchSearchParams } from "./matches-query";

describe("parseMatchSearchParams", () => {
  it("parses valid filters and limit", () => {
    const params = new URLSearchParams({
      company: "12",
      location: " Toronto ",
      posted_after: "2026-12-15",
      limit: "50",
    });
    expect(parseMatchSearchParams(params)).toEqual({
      ok: true,
      query: {
        company: 12,
        location: "Toronto",
        posted_after: "2026-12-15",
        limit: 50,
      },
    });
  });

  it("ignores empty values", () => {
    const params = new URLSearchParams({
      company: "",
      location: "   ",
      posted_after: "",
      limit: "",
    });
    expect(parseMatchSearchParams(params)).toEqual({ ok: true, query: {} });
  });

  it("rejects invalid company, date, location length, and limit bounds", () => {
    expect(parseMatchSearchParams(new URLSearchParams({ company: "abc" })).ok).toBe(false);
    expect(parseMatchSearchParams(new URLSearchParams({ company: "0" })).ok).toBe(false);
    expect(parseMatchSearchParams(new URLSearchParams({ posted_after: "2026-02-30" })).ok).toBe(
      false,
    );
    expect(parseMatchSearchParams(new URLSearchParams({ location: "x".repeat(101) })).ok).toBe(
      false,
    );
    expect(parseMatchSearchParams(new URLSearchParams({ limit: "0" })).ok).toBe(false);
    expect(parseMatchSearchParams(new URLSearchParams({ limit: "201" })).ok).toBe(false);
    expect(parseMatchSearchParams(new URLSearchParams({ limit: "ten" })).ok).toBe(false);
  });
});
