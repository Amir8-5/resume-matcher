import { describe, expect, test } from "vitest";

import {
  describeLevel,
  formatExpiry,
  groupBulletsBySection,
  postedAfterIsoDate,
  type ResumeBullet,
  summarizeSkills,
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

  test("formats expiry cleanly", () => {
    expect(formatExpiry(null)).toBeNull();
    expect(formatExpiry(40)).toBe("Expires in less than a minute");
    expect(formatExpiry(60)).toBe("Expires in about 1 minute");
    expect(formatExpiry(3500)).toBe("Expires in about 59 minutes");
  });

  test("describes a job's level", () => {
    const silent = { level: null, min_years: null, level_gap: null, missing_degree: null };
    expect(describeLevel(silent)).toBeNull();
    expect(describeLevel({ ...silent, level: "junior", min_years: 1 })).toBe(
      "Junior · asks for 1+ year",
    );
    expect(describeLevel({ ...silent, level: "intern", missing_degree: "phd" })).toBe(
      "Intern · for PhD students",
    );
  });

  test("summarizes named skills, must-haves first", () => {
    const none = { covered: 0, total: 0 };
    expect(summarizeSkills({ must: { covered: 3, total: 4 }, nice: none })).toEqual({
      count: "3 of 4",
      caption: "must-have skills",
      strong: true,
    });
    expect(summarizeSkills({ must: { covered: 1, total: 4 }, nice: none })?.strong).toBe(false);
    expect(summarizeSkills({ must: none, nice: { covered: 2, total: 2 } })).toEqual({
      count: "2 of 2",
      caption: "nice-to-have skills",
      strong: false,
    });
    expect(summarizeSkills({ must: none, nice: none })).toBeNull();
  });

  test("computes UTC YYYY-MM-DD cutoff date", () => {
    const ref = new Date("2026-12-19T16:00:00Z");
    expect(postedAfterIsoDate(7, ref)).toBe("2026-12-12");
    expect(postedAfterIsoDate(30, ref)).toBe("2026-11-19");
  });
});
