import { expect, test } from "vitest";

import { formatPostedDate } from "./format";

test("formats in Toronto time, not UTC", () => {
  // 03:30 UTC on Dec 11 is 22:30 on Dec 10 in Toronto (EST, UTC-5).
  expect(formatPostedDate("2026-12-11T03:30:00Z")).toBe("Dec 10, 2026");
  // Daylight time: 03:00 UTC on Jul 1 is 23:00 on Jun 30 (EDT, UTC-4).
  expect(formatPostedDate("2026-07-01T03:00:00+00:00")).toBe("Jun 30, 2026");
});

test("returns null for a missing or unreadable date", () => {
  expect(formatPostedDate(null)).toBeNull();
  expect(formatPostedDate("not a date")).toBeNull();
});
