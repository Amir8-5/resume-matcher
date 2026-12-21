import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";

import type { MatchDetail } from "@/lib/resume-types";

import { MatchBreakdown, MatchBreakdownView } from "./match-breakdown";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const RESUME_ID = "b".repeat(32);

const EMPTY: MatchDetail = {
  resume_id: RESUME_ID,
  job_id: 101,
  must: { covered: 0, total: 0 },
  nice: { covered: 0, total: 0 },
  matched: [],
  possible: [],
  gaps: [],
  unclear: [],
  not_assessed: [],
};

const DETAIL: MatchDetail = {
  ...EMPTY,
  must: { covered: 1, total: 2 },
  matched: [
    {
      requirement: "5+ years of Python",
      kind: "must",
      skills: ["Python"],
      bullet: { section: "experience", entry: "Acme · Developer", text: "Built Python services" },
      years_not_checked: true,
    },
  ],
  possible: [
    {
      requirement: "Works well across teams",
      kind: "nice",
      bullet: { section: "projects", entry: null, text: "Organized a hackathon" },
    },
  ],
  gaps: [{ requirement: "Runs clusters", kind: "must", skills: ["Ansible", "Kubernetes", "Terraform"] }],
  unclear: [{ requirement: "Enjoys ambiguity", kind: "must" }],
  not_assessed: [{ requirement: "BSc in Computer Science", kind: "must", reason: "degree" }],
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderLive() {
  const onExpired = vi.fn();
  const onNotReady = vi.fn();
  render(
    <MatchBreakdown
      resumeId={RESUME_ID}
      jobId={101}
      onExpired={onExpired}
      onNotReady={onNotReady}
    />,
  );
  return { onExpired, onNotReady };
}

describe("MatchBreakdownView", () => {
  test("shows matches, gaps and possible matches in separate sections", () => {
    render(<MatchBreakdownView detail={DETAIL} />);

    const matched = within(screen.getByRole("region", { name: "Matched skills" }));
    expect(matched.getByText("5+ years of Python")).toBeDefined();
    expect(matched.getByText("Your resume shows Python")).toBeDefined();
    expect(matched.getByText("For example, in Experience · Acme · Developer")).toBeDefined();
    expect(matched.getByText(/years of experience, which we don't check yet/)).toBeDefined();

    const gaps = within(screen.getByRole("region", { name: "Gaps" }));
    expect(gaps.getByText("No evidence of Ansible, Kubernetes or Terraform")).toBeDefined();

    const possible = within(screen.getByRole("region", { name: "Possible matches" }));
    expect(possible.getByText("Organized a hackathon")).toBeDefined();
    expect(possible.getByText(/aren't counted/)).toBeDefined();

    expect(screen.getByText(/couldn't judge \(2\)/)).toBeDefined();
    expect(screen.getByText("Degree · not checked yet")).toBeDefined();
  });

  test("explains postings without requirements", () => {
    render(<MatchBreakdownView detail={EMPTY} />);
    expect(screen.getByText(/couldn't find a list of requirements/)).toBeDefined();
    expect(screen.queryByRole("region", { name: "Gaps" })).toBeNull();
  });
});

describe("MatchBreakdown", () => {
  test("loads one job's breakdown", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(json(DETAIL));
    renderLive();
    expect(screen.getByRole("status").textContent).toContain("Comparing your resume");
    expect(await screen.findByRole("region", { name: "Matched skills" })).toBeDefined();
    expect(fetchSpy).toHaveBeenCalledWith(
      `/api/resumes/${RESUME_ID}/matches/101`,
      expect.objectContaining({ cache: "no-store" }),
    );
  });

  test("shows an error and retries", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValueOnce(json(DETAIL));
    renderLive();
    expect((await screen.findByRole("alert")).textContent).toContain("Couldn't reach");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("region", { name: "Gaps" })).toBeDefined();
  });

  test("tells an expired resume apart from a closed posting", async () => {
    const error = (code: string, message: string) => ({ error: { code, message } });
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(json(error("not_found", "Expired"), 404));
    const first = renderLive();
    await vi.waitFor(() => expect(first.onExpired).toHaveBeenCalledOnce());
    cleanup();

    fetchSpy.mockResolvedValueOnce(json(error("job_not_found", "This posting isn't open."), 404));
    const second = renderLive();
    expect((await screen.findByRole("alert")).textContent).toContain("isn't open");
    expect(second.onExpired).not.toHaveBeenCalled();
    cleanup();

    fetchSpy.mockResolvedValueOnce(json(error("not_ready", "Not ready"), 409));
    const third = renderLive();
    await vi.waitFor(() => expect(third.onNotReady).toHaveBeenCalledOnce());
  });
});
