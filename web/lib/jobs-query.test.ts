import { describe, expect, test } from "vitest";

import { hasFilters, jobsHref, parseId, parseJobsQuery, withoutCursor } from "./jobs-query";

describe("parseId", () => {
  test.each([
    ["1", 1],
    ["42", 42],
    ["2147483647", 2147483647],
  ])("reads %s", (value, id) => {
    expect(parseId(value)).toBe(id);
  });

  test.each([undefined, "", "0", "-3", "1.5", "abc", "12abc", "2147483648"])(
    "rejects %s",
    (value) => {
      expect(parseId(value)).toBeNull();
    },
  );
});

describe("parseJobsQuery", () => {
  test("reads every filter and the cursor", () => {
    expect(
      parseJobsQuery({
        company: "3",
        location: " Toronto ",
        posted_after: "2026-12-01",
        cursor: "abc",
      }),
    ).toEqual({ company: 3, location: "Toronto", posted_after: "2026-12-01", cursor: "abc" });
  });

  test("treats empty form fields as no filter", () => {
    expect(parseJobsQuery({ company: "", location: "  ", posted_after: "", cursor: "" })).toEqual(
      {},
    );
  });

  test("uses the first value of a repeated param", () => {
    expect(parseJobsQuery({ company: ["4", "5"] })).toEqual({ company: 4 });
  });

  test.each(["abc", "0", "-1", "1.5", "2147483648"])("drops company=%s", (company) => {
    expect(parseJobsQuery({ company })).toEqual({});
  });

  test.each(["2026-02-30", "2026-1-5", "yesterday"])("drops posted_after=%s", (date) => {
    expect(parseJobsQuery({ posted_after: date })).toEqual({});
  });

  test("cuts location to the API's 100-character limit", () => {
    expect(parseJobsQuery({ location: "x".repeat(150) }).location).toHaveLength(100);
  });
});

describe("jobsHref", () => {
  test("is /jobs with no params", () => {
    expect(jobsHref({})).toBe("/jobs");
  });

  test("encodes filters and cursor", () => {
    expect(jobsHref({ company: 3, location: "Montréal, QC", cursor: "a+b" })).toBe(
      "/jobs?company=3&location=Montr%C3%A9al%2C+QC&cursor=a%2Bb",
    );
  });

  test("round-trips through parseJobsQuery", () => {
    const query = { company: 9, location: "Remote", posted_after: "2026-11-30", cursor: "x=" };
    const params = Object.fromEntries(new URL(jobsHref(query), "http://x").searchParams);
    expect(parseJobsQuery(params)).toEqual(query);
  });
});

test("withoutCursor and hasFilters ignore the cursor", () => {
  expect(withoutCursor({ company: 1, cursor: "abc" })).toEqual({ company: 1 });
  expect(hasFilters({ cursor: "abc" })).toBe(false);
  expect(hasFilters({ location: "Ottawa" })).toBe(true);
});
