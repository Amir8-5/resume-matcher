import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";

import type { Resume } from "@/lib/resume-types";

import { ReviewFlow } from "./review-flow";

const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

afterEach(() => {
  cleanup();
  pushMock.mockReset();
  vi.restoreAllMocks();
});

const SAMPLE_RESUME: Resume = {
  id: "a".repeat(32),
  status: "ready",
  error: null,
  expires_in: 3500,
  level: "intern",
  detected_level: "intern",
  level_note: "graduating May 2028",
  bullets: [
    {
      id: 1,
      section: "experience",
      text: "Built Python and FastAPI services.",
      entry: "Acme · Backend Intern",
      edited: false,
      embedded: true,
    },
    {
      id: 2,
      section: "education",
      text: "B.Sc. Computer Science",
      entry: null,
      edited: false,
      embedded: false,
    },
  ],
};

describe("ReviewFlow", () => {
  test("polls while queued/parsing until ready", async () => {
    const queued: Resume = { ...SAMPLE_RESUME, status: "parsing", bullets: [] };
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify(SAMPLE_RESUME), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    render(<ReviewFlow resumeId={SAMPLE_RESUME.id} initialResume={queued} pollIntervalMs={10} />);

    expect(screen.getByText(/Reading your resume/i)).toBeDefined();
    expect(await screen.findByText("Built Python and FastAPI services.")).toBeDefined();
    expect(screen.getByText("Acme · Backend Intern")).toBeDefined();
    expect(screen.getByText("Used for matching")).toBeDefined();
    expect(screen.getByText("Context only")).toBeDefined();
    const matchesLink = screen.getByRole("link", { name: /Find matches/i });
    expect(matchesLink.getAttribute("href")).toBe(`/resumes/${SAMPLE_RESUME.id}/matches`);
  });

  test("edits a bullet via PATCH /api/resumes/[id]/bullets and polls embedding to ready", async () => {
    const embeddingResponse: Resume = {
      ...SAMPLE_RESUME,
      status: "embedding",
      bullets: [
        {
          ...SAMPLE_RESUME.bullets[0],
          text: "Built Python, FastAPI, and PostgreSQL services.",
          edited: true,
        },
        SAMPLE_RESUME.bullets[1],
      ],
    };
    const readyAfterEmbed: Resume = { ...embeddingResponse, status: "ready" };

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify(embeddingResponse), {
          status: 202,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(readyAfterEmbed), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );

    render(
      <ReviewFlow resumeId={SAMPLE_RESUME.id} initialResume={SAMPLE_RESUME} pollIntervalMs={10} />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Edit Experience bullet 1" }));
    const textarea = screen.getByLabelText("Bullet text") as HTMLTextAreaElement;
    fireEvent.change(textarea, {
      target: { value: "Built Python, FastAPI, and PostgreSQL services." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(
      await screen.findByText("Built Python, FastAPI, and PostgreSQL services."),
    ).toBeDefined();
    await waitFor(() => {
      expect(screen.getByRole("link", { name: /Find matches/i })).toBeDefined();
    });
    expect(fetchSpy).toHaveBeenCalledWith(
      `/api/resumes/${SAMPLE_RESUME.id}/bullets`,
      expect.objectContaining({ method: "PATCH" }),
    );
  });

  test("adds and deletes bullets via PATCH /bullets", async () => {
    const afterAdd: Resume = {
      ...SAMPLE_RESUME,
      bullets: [
        ...SAMPLE_RESUME.bullets,
        {
          id: 3,
          section: "projects",
          text: "Built a vector search engine in C++.",
          entry: "Side project",
          edited: true,
          embedded: true,
        },
      ],
    };
    const afterDelete: Resume = {
      ...SAMPLE_RESUME,
      bullets: [SAMPLE_RESUME.bullets[1]],
    };

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify(afterAdd), {
          status: 202,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(afterDelete), {
          status: 202,
          headers: { "Content-Type": "application/json" },
        }),
      );

    render(
      <ReviewFlow resumeId={SAMPLE_RESUME.id} initialResume={SAMPLE_RESUME} pollIntervalMs={10} />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Add bullet" }));
    fireEvent.change(screen.getByLabelText("Section"), { target: { value: "projects" } });
    fireEvent.change(screen.getByLabelText(/Role, project, or context/i), {
      target: { value: "Side project" },
    });
    fireEvent.change(screen.getByLabelText("New bullet"), {
      target: { value: "Built a vector search engine in C++." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add bullet" }));

    expect(await screen.findByText("Built a vector search engine in C++.")).toBeDefined();

    fireEvent.click(screen.getByRole("button", { name: "Delete Experience bullet 1" }));

    await waitFor(() => {
      expect(screen.queryByText("Built Python and FastAPI services.")).toBeNull();
    });
    expect(fetchSpy).toHaveBeenCalledTimes(2);
    // With only an Education bullet left, Find matches should be disabled.
    const disabledBtn = screen.getByRole("button", { name: /Find matches/i }) as HTMLButtonElement;
    expect(disabledBtn.disabled).toBe(true);
  });

  test("shows the detected level, saves another one, and resets", async () => {
    const respond = (resume: Resume) => new Response(JSON.stringify(resume), { status: 200 });
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(respond({ ...SAMPLE_RESUME, level: "junior" }))
      .mockResolvedValueOnce(respond(SAMPLE_RESUME));
    const checked = (name: string) =>
      (screen.getByRole("radio", { name }) as HTMLInputElement).checked;

    render(<ReviewFlow resumeId={SAMPLE_RESUME.id} initialResume={SAMPLE_RESUME} />);
    expect(screen.getByText(/graduating May 2028/)).toBeDefined();
    expect(checked("Intern")).toBe(true);

    fireEvent.click(screen.getByRole("radio", { name: "Junior" }));
    expect(checked("Junior")).toBe(true);
    await waitFor(() =>
      expect(
        (screen.getByRole("button", { name: "Reset to Intern" }) as HTMLButtonElement).disabled,
      ).toBe(false),
    );
    expect(fetchSpy).toHaveBeenLastCalledWith(
      `/api/resumes/${SAMPLE_RESUME.id}/level`,
      expect.objectContaining({ method: "PATCH", body: JSON.stringify({ level: "junior" }) }),
    );

    fireEvent.click(screen.getByRole("button", { name: "Reset to Intern" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: /Reset to/ })).toBeNull());
    expect(checked("Intern")).toBe(true);
    expect(fetchSpy).toHaveBeenLastCalledWith(
      `/api/resumes/${SAMPLE_RESUME.id}/level`,
      expect.objectContaining({ body: JSON.stringify({ level: null }) }),
    );
  });

  test("goes back to the saved level when saving fails", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new Error("offline"));
    render(<ReviewFlow resumeId={SAMPLE_RESUME.id} initialResume={SAMPLE_RESUME} />);

    fireEvent.click(screen.getByRole("radio", { name: "Senior" }));

    expect(await screen.findByRole("alert")).toBeDefined();
    expect((screen.getByRole("radio", { name: "Intern" }) as HTMLInputElement).checked).toBe(true);
  });

  test("asks for a level when none was detected", () => {
    const unknown: Resume = {
      ...SAMPLE_RESUME,
      level: null,
      detected_level: null,
      level_note: null,
    };
    render(<ReviewFlow resumeId={unknown.id} initialResume={unknown} />);

    expect(screen.getByText(/couldn't tell your level/)).toBeDefined();
    for (const radio of screen.getAllByRole("radio")) {
      expect((radio as HTMLInputElement).checked).toBe(false);
    }
  });

  test("deletes resume after confirmation and navigates back to /upload", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(new Response(null, { status: 204 }));

    render(
      <ReviewFlow resumeId={SAMPLE_RESUME.id} initialResume={SAMPLE_RESUME} pollIntervalMs={10} />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Delete resume/i }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));

    await waitFor(() => {
      expect(pushMock).toHaveBeenCalledWith("/upload");
    });
  });

  test("renders failed parse state with link to re-upload", () => {
    const failed: Resume = {
      ...SAMPLE_RESUME,
      status: "failed",
      error: "This file has no readable text.",
      bullets: [],
    };
    render(<ReviewFlow resumeId={failed.id} initialResume={failed} />);

    expect(screen.getByText(/couldn't read this resume/i)).toBeDefined();
    expect(screen.getByText("This file has no readable text.")).toBeDefined();
    expect(screen.getByRole("link", { name: /Upload another resume/i }).getAttribute("href")).toBe(
      "/upload",
    );
  });

  test("409 conflict preserves error alert while reloading latest resume", async () => {
    const updatedServer: Resume = {
      ...SAMPLE_RESUME,
      bullets: [
        { ...SAMPLE_RESUME.bullets[0], text: "Server updated bullet." },
        SAMPLE_RESUME.bullets[1],
      ],
    };
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            error: {
              code: "conflict",
              message: "This resume changed while saving. Reload and try again.",
            },
          }),
          { status: 409, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(updatedServer), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );

    render(<ReviewFlow resumeId={SAMPLE_RESUME.id} initialResume={SAMPLE_RESUME} />);

    fireEvent.click(screen.getByRole("button", { name: "Edit Experience bullet 1" }));
    fireEvent.change(screen.getByLabelText("Bullet text"), {
      target: { value: "My stale edit" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("This resume changed while saving.");
  });

  test("ignores stale overlapping poll when a newer PATCH runs during embedding", async () => {
    const embeddingResume: Resume = { ...SAMPLE_RESUME, status: "embedding" };
    let resolveStalePoll: ((res: Response) => void) | undefined;
    const newerResume: Resume = {
      ...SAMPLE_RESUME,
      status: "ready",
      bullets: [
        { ...SAMPLE_RESUME.bullets[0], text: "Newer saved bullet.", edited: true },
        SAMPLE_RESUME.bullets[1],
      ],
    };

    let callNum = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation((_url, init) => {
      callNum += 1;
      if (callNum === 1 && (!init?.method || init.method === "GET")) {
        return new Promise((resolve) => {
          resolveStalePoll = resolve;
        });
      }
      return Promise.resolve(
        new Response(JSON.stringify(newerResume), {
          status: 202,
          headers: { "Content-Type": "application/json" },
        }),
      );
    });

    render(
      <ReviewFlow
        resumeId={SAMPLE_RESUME.id}
        initialResume={embeddingResume}
        pollIntervalMs={5}
      />,
    );

    await waitFor(() => {
      expect(resolveStalePoll).toBeDefined();
    });

    fireEvent.click(screen.getByRole("button", { name: "Edit Experience bullet 1" }));
    fireEvent.change(screen.getByLabelText("Bullet text"), {
      target: { value: "Newer saved bullet." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Newer saved bullet.")).toBeDefined();

    // Now resolve the earlier stale poll with old bullets; UI must keep newer bullets.
    resolveStalePoll?.(
      new Response(JSON.stringify(SAMPLE_RESUME), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await new Promise((r) => setTimeout(r, 20));
    expect(screen.getByText("Newer saved bullet.")).toBeDefined();
  });

  test("restarts polling after 3 consecutive failures via Check status again (embedding)", async () => {
    const embeddingResume: Resume = { ...SAMPLE_RESUME, status: "embedding" };
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockRejectedValueOnce(new TypeError("net 1"))
      .mockRejectedValueOnce(new TypeError("net 2"))
      .mockRejectedValueOnce(new TypeError("net 3"))
      .mockResolvedValueOnce(
        new Response(JSON.stringify(embeddingResume), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(SAMPLE_RESUME), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );

    render(
      <ReviewFlow
        resumeId={SAMPLE_RESUME.id}
        initialResume={embeddingResume}
        pollIntervalMs={5}
      />,
    );

    const retryBtn = await screen.findByRole("button", { name: /Check status again/i });
    fireEvent.click(retryBtn);

    await waitFor(() => {
      expect(screen.getByRole("link", { name: /Find matches/i })).toBeDefined();
    });
    expect(fetchSpy).toHaveBeenCalledTimes(5);
  });

  test("transitions to expired card if polling gets 404", async () => {
    const queued: Resume = { ...SAMPLE_RESUME, status: "queued", bullets: [] };
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { code: "not_found", message: "Gone" } }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      }),
    );

    render(<ReviewFlow resumeId={SAMPLE_RESUME.id} initialResume={queued} pollIntervalMs={5} />);

    expect(await screen.findByText(/Resume expired/i)).toBeDefined();
  });
});
