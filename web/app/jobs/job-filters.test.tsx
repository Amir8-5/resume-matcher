import { cleanup, render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";
import { afterEach, expect, test, vi } from "vitest";

import { JobFilters } from "./job-filters";

// next/form needs the App Router mounted; a plain form is enough to check the fields.
vi.mock("next/form", () => ({
  default: (props: ComponentProps<"form">) => <form {...props} />,
}));

afterEach(cleanup);

const companies = [
  { id: 1, name: "Shopify", job_count: 42 },
  { id: 2, name: "Wealthsimple", job_count: 5 },
];

test("lists companies with their job counts", () => {
  render(<JobFilters companies={companies} values={{}} />);
  const options = screen.getAllByRole("option").map((option) => option.textContent);
  expect(options).toEqual(["All companies", "Shopify (42)", "Wealthsimple (5)"]);
});

test("fills the fields from the current filters", () => {
  render(
    <JobFilters
      companies={companies}
      values={{ company: 2, location: "Toronto", posted_after: "2026-12-01" }}
    />,
  );
  expect((screen.getByLabelText("Company") as HTMLSelectElement).value).toBe("2");
  expect((screen.getByLabelText("Location") as HTMLInputElement).value).toBe("Toronto");
  expect((screen.getByLabelText("Posted after") as HTMLInputElement).value).toBe("2026-12-01");
});

test("shows Clear only when a filter is set", () => {
  render(<JobFilters companies={companies} values={{ cursor: "abc" }} />);
  expect(screen.queryByRole("link", { name: "Clear" })).toBeNull();
  cleanup();

  render(<JobFilters companies={companies} values={{ location: "Ottawa" }} />);
  expect(screen.getByRole("link", { name: "Clear" }).getAttribute("href")).toBe("/jobs");
});

test("doesn't carry the cursor into a new search", () => {
  const { container } = render(<JobFilters companies={companies} values={{ cursor: "abc" }} />);
  expect(container.querySelector('[name="cursor"]')).toBeNull();
});
