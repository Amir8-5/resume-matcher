import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { SAMPLE_UPLOAD_STATES, UPLOAD_CONSTRAINTS } from "./fixtures";
import { UploadScreen } from "./upload-screen";

afterEach(cleanup);

test("renders idle upload constraints and accessible file input", () => {
  render(<UploadScreen constraints={UPLOAD_CONSTRAINTS} />);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Upload your resume");
  expect(screen.getByLabelText("Resume file (PDF or DOCX)")).toBeDefined();
  expect(screen.getByText("PDF or DOCX · Up to 2 MB · Max 3 pages")).toBeDefined();
});

test("rejects unsupported file types on selection", () => {
  render(<UploadScreen constraints={UPLOAD_CONSTRAINTS} />);
  const input = screen.getByLabelText("Resume file (PDF or DOCX)") as HTMLInputElement;
  const badFile = new File(["hello"], "resume.png", { type: "image/png" });
  fireEvent.change(input, { target: { files: [badFile] } });

  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain("resume.png");
  expect(alert.textContent).toContain("PDF or DOCX");
});

test("rejects files larger than 2 MB", () => {
  render(<UploadScreen constraints={UPLOAD_CONSTRAINTS} />);
  const input = screen.getByLabelText("Resume file (PDF or DOCX)") as HTMLInputElement;
  const bigFile = new File([new Uint8Array(3 * 1024 * 1024)], "big.pdf", {
    type: "application/pdf",
  });
  fireEvent.change(input, { target: { files: [bigFile] } });

  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain("big.pdf");
  expect(alert.textContent).toContain("2 MB");
});

test("enters uploading state for a valid PDF and allows cancelling", () => {
  render(<UploadScreen constraints={UPLOAD_CONSTRAINTS} />);
  const input = screen.getByLabelText("Resume file (PDF or DOCX)") as HTMLInputElement;
  const validFile = new File(["%PDF-1.4"], "maya_resume.pdf", { type: "application/pdf" });
  fireEvent.change(input, { target: { files: [validFile] } });

  expect(screen.getByRole("status").textContent).toBe("Uploading your resume…");
  expect(screen.getByText("maya_resume.pdf")).toBeDefined();

  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.getByRole("button", { name: "Choose PDF or DOCX" })).toBeDefined();
});

test("shows rate limit message with retry minutes and disables upload", () => {
  render(
    <UploadScreen
      constraints={UPLOAD_CONSTRAINTS}
      initialState={SAMPLE_UPLOAD_STATES["rate-limited"]}
    />,
  );
  expect(screen.getByRole("alert").textContent).toContain(
    "Too many uploads, try again in 7 minutes.",
  );
  expect(
    (screen.getByRole("button", { name: "Choose PDF or DOCX" }) as HTMLButtonElement).disabled,
  ).toBe(true);
});
