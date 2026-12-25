import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";

import { UploadFlow } from "./upload-flow";

const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

afterEach(() => {
  cleanup();
  pushMock.mockReset();
  vi.restoreAllMocks();
});

describe("UploadFlow", () => {
  test("rejects unsupported file type client-side without calling fetch", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    render(<UploadFlow />);

    const input = screen.getByLabelText(/Resume file/i) as HTMLInputElement;
    const png = new File(["img"], "scan.png", { type: "image/png" });
    fireEvent.change(input, { target: { files: [png] } });

    expect(screen.getByRole("alert").textContent).toMatch(/scan\.png.*not|isn't a supported/i);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  test("rejects files over 2 MB client-side", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    render(<UploadFlow />);

    const input = screen.getByLabelText(/Resume file/i) as HTMLInputElement;
    const big = new File([new Uint8Array(2 * 1024 * 1024 + 10)], "big.pdf", {
      type: "application/pdf",
    });
    fireEvent.change(input, { target: { files: [big] } });

    expect(screen.getByRole("alert").textContent).toMatch(/big\.pdf.*exceeds the 2 MB limit/i);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  test("posts valid PDF to /api/resumes and navigates to /resumes/[id]", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ id: "abc123def456", status: "queued" }), {
        status: 202,
        headers: { "Content-Type": "application/json" },
      }),
    );

    render(<UploadFlow />);
    const input = screen.getByLabelText(/Resume file/i) as HTMLInputElement;
    const pdf = new File(["%PDF-1.4"], "resume.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [pdf] } });

    await waitFor(() => {
      expect(pushMock).toHaveBeenCalledWith("/resumes/abc123def456");
    });
    expect(fetchSpy).toHaveBeenCalledWith(
      "/api/resumes",
      expect.objectContaining({ method: "POST", body: expect.any(FormData) }),
    );
  });

  test("surfaces 400 server error (e.g. too many pages)", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          error: { code: "too_many_pages", message: "Resumes can be at most 3 pages." },
        }),
        { status: 400, headers: { "Content-Type": "application/json" } },
      ),
    );

    render(<UploadFlow />);
    const input = screen.getByLabelText(/Resume file/i) as HTMLInputElement;
    const pdf = new File(["%PDF-1.4"], "long.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [pdf] } });

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Resumes can be at most 3 pages.");
  });

  test("shows the API's message when the visitor hits a limit", async () => {
    const message = "Too many new resumes from your network. Try again in 42 minutes.";
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ error: { code: "rate_limited", message } }), {
        status: 429,
        headers: { "Content-Type": "application/json", "Retry-After": "2520" },
      }),
    );

    render(<UploadFlow />);
    const input = screen.getByLabelText(/Resume file/i) as HTMLInputElement;
    const pdf = new File(["%PDF-1.4"], "resume.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [pdf] } });

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe(message);
  });

  test("falls back to Retry-After minutes for a 429 without a message", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response("Too many requests", { status: 429, headers: { "Retry-After": "120" } }),
    );

    render(<UploadFlow />);
    const input = screen.getByLabelText(/Resume file/i) as HTMLInputElement;
    const pdf = new File(["%PDF-1.4"], "resume.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [pdf] } });

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/2 minutes/i);
  });

  test("cancel aborts in-flight upload and returns to dropzone", async () => {
    let capturedSignal: AbortSignal | undefined;
    vi.spyOn(globalThis, "fetch").mockImplementation((_url, init) => {
      capturedSignal = init?.signal as AbortSignal | undefined;
      return new Promise((_resolve, reject) => {
        capturedSignal?.addEventListener("abort", () => {
          reject(Object.assign(new Error("aborted"), { name: "AbortError" }));
        });
      });
    });

    render(<UploadFlow />);
    const input = screen.getByLabelText(/Resume file/i) as HTMLInputElement;
    const pdf = new File(["%PDF-1.4"], "resume.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [pdf] } });

    const cancelBtn = await screen.findByRole("button", { name: "Cancel" });
    fireEvent.click(cancelBtn);

    expect(capturedSignal?.aborted).toBe(true);
    expect(screen.getByRole("button", { name: "Choose PDF or DOCX" })).toBeDefined();
  });

  test("handles drag-and-drop upload and network failures cleanly", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("network down"));

    render(<UploadFlow />);
    const dropHeading = screen.getByText("Drop your resume here");
    const dropzone = dropHeading.closest("div")?.parentElement as HTMLElement;
    const docx = new File(["docx"], "resume.docx", {
      type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    });

    fireEvent.drop(dropzone, { dataTransfer: { files: [docx] } });

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/couldn't reach/i);
  });
});
