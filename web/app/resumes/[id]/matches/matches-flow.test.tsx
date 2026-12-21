import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, describe, expect, test, vi } from "vitest";

import type { CompanyFilter, MatchItem } from "@/lib/resume-types";

import { MatchesFlow } from "./matches-flow";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const RESUME_ID = "b".repeat(32);

const COMPANIES: CompanyFilter[] = [
  { id: 1, name: "Faire", job_count: 14 },
  { id: 2, name: "Cohere", job_count: 8 },
];

const INITIAL_ITEMS: MatchItem[] = [
  {
    job_id: 101,
    title: "Backend Engineer",
    company_name: "Faire",
    location_raw: "Waterloo, ON",
    posted_at: "2026-12-15T12:00:00Z",
    url: "https://boards.greenhouse.io/faire/jobs/101",
    score: 0.61,
    must: { covered: 4, total: 5 },
    nice: { covered: 0, total: 1 },
    also_in: ["Vancouver, BC"],
    level: "senior",
    min_years: 5,
    level_gap: "above",
    missing_degree: null,
  },
  {
    job_id: 202,
    title: "Search Engineer",
    company_name: "Cohere",
    location_raw: "Toronto, ON",
    posted_at: "2026-12-12T12:00:00Z",
    url: "https://boards.greenhouse.io/cohere/jobs/202",
    score: 0.2,
    must: { covered: 0, total: 0 },
    nice: { covered: 0, total: 0 },
    also_in: [],
    level: null,
    min_years: null,
    level_gap: null,
    missing_degree: null,
  },
];

// Each selected job loads its own breakdown (tested in match-breakdown.test.tsx); these
// tests are about the list, so stand in for it.
vi.mock("./match-breakdown", () => ({
  MatchBreakdown: ({ jobId, onExpired }: { jobId: number; onExpired: () => void }) => (
    <button type="button" onClick={onExpired}>
      breakdown {jobId}
    </button>
  ),
}));

describe("MatchesFlow", () => {
  test("renders ranked matches and updates detail pane on selection", () => {
    render(
      <MatchesFlow
        resumeId={RESUME_ID}
        initialItems={INITIAL_ITEMS}
        companies={COMPANIES}
        level="intern"
        debounceMs={0}
      />,
    );

    expect(screen.getByText("2 matches")).toBeDefined();
    expect(screen.getByText(/how close they are to Intern level/)).toBeDefined();
    // Once in the list and once in the open job.
    expect(screen.getAllByText("Senior · asks for 5+ years · above your level")).toHaveLength(2);
    expect(screen.getByRole("heading", { level: 2, name: "Backend Engineer" })).toBeDefined();
    expect(screen.getByText("4 of 5 skills")).toBeDefined();
    expect(screen.getByText("4 of 5")).toBeDefined();
    expect(screen.getByText("must-have skills")).toBeDefined();
    expect(screen.getByText("Also posted in Vancouver, BC")).toBeDefined();
    expect(screen.getByText("breakdown 101")).toBeDefined();
    expect(screen.getByRole("link", { name: /View job details/i }).getAttribute("href")).toBe(
      "/jobs/101",
    );
    expect(
      screen.getByRole("link", { name: /View original posting/i }).getAttribute("href"),
    ).toBe("https://boards.greenhouse.io/faire/jobs/101");
    expect(screen.getByRole("link", { name: /Back to resume review/i }).getAttribute("href")).toBe(
      `/resumes/${RESUME_ID}`,
    );

    fireEvent.click(screen.getByRole("button", { name: /Search Engineer/i }));
    expect(screen.getByRole("heading", { level: 2, name: "Search Engineer" })).toBeDefined();
    expect(screen.getByText("No named skills to compare")).toBeDefined();
    expect(screen.getByText("breakdown 202")).toBeDefined();
    expect(screen.getByRole("link", { name: /View job details/i }).getAttribute("href")).toBe(
      "/jobs/202",
    );
  });

  test("queries /api/resumes/[id]/matches when filters change and clears cleanly", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ resume_id: RESUME_ID, items: [INITIAL_ITEMS[1]] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ resume_id: RESUME_ID, items: INITIAL_ITEMS }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );

    render(
      <MatchesFlow
        resumeId={RESUME_ID}
        initialItems={INITIAL_ITEMS}
        companies={COMPANIES}
        debounceMs={0}
      />,
    );

    fireEvent.change(screen.getByLabelText("Company"), { target: { value: "2" } });

    await waitFor(() => {
      expect(screen.getByText("1 match")).toBeDefined();
    });
    expect(fetchSpy).toHaveBeenCalledWith(
      `/api/resumes/${RESUME_ID}/matches?company=2`,
      expect.objectContaining({ cache: "no-store" }),
    );

    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    await waitFor(() => {
      expect(screen.getByText("2 matches")).toBeDefined();
    });
  });

  test("renders not-ready state with link back to review", () => {
    render(
      <MatchesFlow
        resumeId={RESUME_ID}
        initialItems={[]}
        companies={COMPANIES}
        initialNotReady
      />,
    );

    expect(screen.getByText(/still being prepared/i)).toBeDefined();
    expect(screen.getByRole("link", { name: /Back to resume review/i }).getAttribute("href")).toBe(
      `/resumes/${RESUME_ID}`,
    );
  });

  test("transitions to expired state when filter fetch returns 404", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { code: "not_found", message: "Expired" } }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      }),
    );

    render(
      <MatchesFlow
        resumeId={RESUME_ID}
        initialItems={INITIAL_ITEMS}
        companies={COMPANIES}
        debounceMs={0}
      />,
    );

    fireEvent.change(screen.getByLabelText("Location"), { target: { value: "Toronto" } });

    expect(await screen.findByText(/Resume expired/i)).toBeDefined();
    expect(screen.getByRole("link", { name: /Upload your resume/i }).getAttribute("href")).toBe(
      "/upload",
    );
  });

  test("shows the expired state when a breakdown reports it", () => {
    render(
      <MatchesFlow resumeId={RESUME_ID} initialItems={INITIAL_ITEMS} companies={COMPANIES} />,
    );
    fireEvent.click(screen.getByText("breakdown 101"));
    expect(screen.getByText(/Resume expired/i)).toBeDefined();
  });

  test("does not refetch on initial mount under React StrictMode", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    render(
      <StrictMode>
        <MatchesFlow
          resumeId={RESUME_ID}
          initialItems={INITIAL_ITEMS}
          companies={COMPANIES}
          debounceMs={0}
        />
      </StrictMode>,
    );

    await new Promise((r) => setTimeout(r, 25));
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  test("sends posted_after param and hides empty-state copy while initialError is shown", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ resume_id: RESUME_ID, items: INITIAL_ITEMS }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    render(
      <MatchesFlow
        resumeId={RESUME_ID}
        initialItems={[]}
        companies={COMPANIES}
        initialError="Service temporarily unavailable."
        debounceMs={0}
      />,
    );

    expect(screen.getByRole("alert").textContent).toContain("Service temporarily unavailable.");
    expect(screen.queryByText(/No matches found/i)).toBeNull();
    expect(screen.queryByText("0 matches")).toBeNull();

    fireEvent.change(screen.getByLabelText("Posted within"), { target: { value: "7" } });
    await waitFor(() => {
      expect(screen.getByText("2 matches")).toBeDefined();
    });
    expect(fetchSpy.mock.calls[0]?.[0]).toMatch(
      new RegExp(`/api/resumes/${RESUME_ID}/matches\\?posted_after=\\d{4}-\\d{2}-\\d{2}`),
    );
  });

  test("omits unsafe non-http external URL and handles 409 on filter fetch", async () => {
    const unsafeItem: MatchItem = { ...INITIAL_ITEMS[0], url: "javascript:alert(1)" };
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { code: "not_ready", message: "Not ready" } }), {
        status: 409,
        headers: { "Content-Type": "application/json" },
      }),
    );

    render(
      <MatchesFlow
        resumeId={RESUME_ID}
        initialItems={[unsafeItem]}
        companies={COMPANIES}
        debounceMs={0}
      />,
    );

    expect(screen.queryByRole("link", { name: /View original posting/i })).toBeNull();

    fireEvent.change(screen.getByLabelText("Company"), { target: { value: "1" } });
    expect(await screen.findByText(/still being prepared/i)).toBeDefined();
  });
});
