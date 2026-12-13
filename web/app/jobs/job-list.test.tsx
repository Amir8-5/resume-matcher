import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import type { JobListItem } from "@/lib/api/jobs";

import { JobList } from "./job-list";

afterEach(cleanup);

const job = (overrides: Partial<JobListItem> = {}): JobListItem => ({
  id: 7,
  title: "Backend Engineer",
  company_name: "Shopify",
  location_raw: "Toronto, ON",
  posted_at: "2026-12-10T15:00:00Z",
  url: "https://boards.greenhouse.io/shopify/jobs/7",
  ...overrides,
});

test("links each title to its detail page and shows company, location and date", () => {
  render(<JobList jobs={[job()]} filtered={false} />);
  const link = screen.getByRole("link", { name: "Backend Engineer" });
  expect(link.getAttribute("href")).toBe("/jobs/7");
  expect(screen.getByText("Shopify · Toronto, ON · Dec 10, 2026")).toBeDefined();
});

test("leaves out a missing location and date", () => {
  render(<JobList jobs={[job({ location_raw: null, posted_at: null })]} filtered={false} />);
  expect(screen.getByText("Shopify")).toBeDefined();
});

test("renders one item per job", () => {
  render(<JobList jobs={[job(), job({ id: 8, title: "Data Analyst" })]} filtered={false} />);
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
});

test("says when filters match nothing", () => {
  render(<JobList jobs={[]} filtered />);
  expect(screen.getByText("No jobs match these filters.")).toBeDefined();
});

test("says when there are no jobs at all", () => {
  render(<JobList jobs={[]} filtered={false} />);
  expect(screen.getByText("No jobs found.")).toBeDefined();
});
