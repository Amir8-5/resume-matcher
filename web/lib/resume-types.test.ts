import { describe, expect, test } from "vitest";

import {
  formatExpiry,
  formatMatchPercent,
  groupBulletsBySection,
  postedAfterIsoDate,
  type ResumeBullet,
} from "./resume-types";

describe("resume-types helpers", () => {
  test("groups bullets in canonical section order and preserves order within sections", () => {
    const bullets: ResumeBullet[] = [
      { id: 1, section: "education", text: "BSc", entry: null, edited: false, embedded: false },
      { id: 2, section: "experience", text: "First", entry: "Co", edited: false, embedded: true },
      { id: 3, section: "skills", text: "Python", entry: null, edited: false, embedded: true },
      { id: 4, section: "experience", text: "Second", entry: "Co", edited: true, embedded: true },
    ];

    const groups = groupBulletsBySection(bullets);
    expect(groups.map((g) => g.kind)).toEqual(["experience", "skills", "education"]);
    expect(groups[0].bullets.map((b) => b.id)).toEqual([2, 4]);
    expect(groups[0].embedded).toBe(true);
    expect(groups[2].embedded).toBe(false);
  });

  test("formats expiry and match percentage cleanly", () => {
    expect(formatExpiry(null)).toBeNull();
    expect(formatExpiry(40)).toBe("Expires in less than a minute");
    expect(formatExpiry(60)).toBe("Expires in about 1 minute");
    expect(formatExpiry(3500)).toBe("Expires in about 59 minutes");

    expect(formatMatchPercent(0.916)).toBe(92);
    expect(formatMatchPercent(-0.1)).toBe(0);
    expect(formatMatchPercent(1.2)).toBe(100);
    expect(formatMatchPercent(Number.NaN)).toBe(0);
  });

  test("computes UTC YYYY-MM-DD cutoff date", () => {
    const ref = new Date("2026-12-19T16:00:00Z");
    expect(postedAfterIsoDate(7, ref)).toBe("2026-12-12");
    expect(postedAfterIsoDate(30, ref)).toBe("2026-11-19");
  });
});
