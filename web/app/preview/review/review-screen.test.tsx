import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { SAMPLE_PARSED_RESUME } from "./fixtures";
import { ReviewScreen } from "./review-screen";

afterEach(cleanup);

test("renders reading state when parsing is in progress", () => {
  render(<ReviewScreen resume={SAMPLE_PARSED_RESUME} initialMode="reading" />);
  expect(screen.getByRole("status").textContent).toContain("Reading your resume…");
  expect(screen.queryByRole("button", { name: "Find matches" })).toBeNull();
});

test("renders detected seniority and lets the user change the level", () => {
  render(<ReviewScreen resume={SAMPLE_PARSED_RESUME} />);
  expect(
    screen.getByText(/We read you as/, {
      exact: false,
    }).textContent,
  ).toBe("We read you as New grad (2026 grad, 1.5 years of internships).");

  const newGradRadio = screen.getByLabelText("New grad") as HTMLInputElement;
  const juniorRadio = screen.getByLabelText("Junior") as HTMLInputElement;
  expect(newGradRadio.checked).toBe(true);

  fireEvent.click(juniorRadio);
  expect(juniorRadio.checked).toBe(true);
  expect(screen.getByRole("button", { name: "Reset to New grad" })).toBeDefined();
});

test("groups parsed bullets by section and supports inline editing", () => {
  render(<ReviewScreen resume={SAMPLE_PARSED_RESUME} />);
  expect(screen.getByRole("heading", { name: "Experience" })).toBeDefined();
  expect(screen.getByRole("heading", { name: "Projects" })).toBeDefined();
  expect(screen.getByRole("heading", { name: "Skills" })).toBeDefined();
  expect(screen.getByRole("heading", { name: "Education" })).toBeDefined();

  fireEvent.click(screen.getByRole("button", { name: "Edit Experience bullet 1" }));
  const textarea = screen.getByLabelText("Edit Experience bullet 1") as HTMLTextAreaElement;
  fireEvent.change(textarea, {
    target: { value: "Built FastAPI payout services on PostgreSQL, reducing retry failures by 40%." },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));

  expect(
    screen.getByText(
      "Built FastAPI payout services on PostgreSQL, reducing retry failures by 40%.",
    ),
  ).toBeDefined();
  expect(screen.getByText("Edited")).toBeDefined();
});

test("Find matches triggers confirmation status with the selected level", () => {
  render(<ReviewScreen resume={SAMPLE_PARSED_RESUME} />);
  fireEvent.click(screen.getByLabelText("Mid"));
  fireEvent.click(screen.getByRole("button", { name: "Find matches" }));

  const status = screen.getByRole("status");
  expect(status.textContent).toContain("8 bullets as Mid");
});
