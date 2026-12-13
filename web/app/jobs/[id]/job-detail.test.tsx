import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import type { Job } from "@/lib/api/jobs";

import { JobDetail } from "./job-detail";

afterEach(cleanup);

const job = (overrides: Partial<Job> = {}): Job => ({
  id: 7,
  title: "Backend Engineer",
  company_name: "Shopify",
  location_raw: "Toronto, ON",
  posted_at: "2026-12-10T15:00:00Z",
  url: "https://boards.greenhouse.io/shopify/jobs/7",
  status: "open",
  snippet: "We're looking for a backend engineer to build checkout.",
  ...overrides,
});

test("shows the title, company, location, date and snippet", () => {
  render(<JobDetail job={job()} />);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Backend Engineer");
  expect(screen.getByText("Shopify · Toronto, ON")).toBeDefined();
  expect(screen.getByText("Posted Dec 10, 2026")).toBeDefined();
  expect(screen.getByText("We're looking for a backend engineer to build checkout.")).toBeDefined();
});

test("links to the original posting in a new tab", () => {
  render(<JobDetail job={job()} />);
  const link = screen.getByRole("link", { name: /View the full posting/ });
  expect(link.getAttribute("href")).toBe("https://boards.greenhouse.io/shopify/jobs/7");
  expect(link.getAttribute("target")).toBe("_blank");
  expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  expect(link.textContent).toContain("(opens in a new tab)");
});

test("an open job has no Closed badge or note", () => {
  render(<JobDetail job={job()} />);
  expect(screen.queryByText("Closed")).toBeNull();
  expect(screen.queryByText(/posting is closed/)).toBeNull();
});

test("a closed job gets the badge and the note", () => {
  render(<JobDetail job={job({ status: "closed" })} />);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Backend Engineer Closed");
  expect(screen.getByText(/posting is closed/)).toBeDefined();
  expect(screen.getByRole("link", { name: /View the full posting/ })).toBeDefined();
});

test("leaves out a missing location, date and snippet", () => {
  render(<JobDetail job={job({ location_raw: null, posted_at: null, snippet: null })} />);
  expect(screen.getByText("Shopify")).toBeDefined();
  expect(screen.queryByText(/^Posted/)).toBeNull();
  expect(screen.queryByText(/backend engineer to build/)).toBeNull();
});

test("doesn't link to a non-web URL", () => {
  render(<JobDetail job={job({ url: "javascript:alert(1)" })} />);
  expect(screen.queryByRole("link")).toBeNull();
});
