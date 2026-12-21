import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { SiteFooter } from "./site-footer";
import { SiteHeader } from "./site-header";
import { SiteNavLinks } from "./site-nav";

vi.mock("next/navigation", () => ({
  usePathname: () => "/jobs",
}));

afterEach(cleanup);

test("header renders brand and Home/Upload/Jobs navigation links", () => {
  render(<SiteHeader />);
  expect(screen.getByRole("link", { name: "Resume matcher" }).getAttribute("href")).toBe("/");
  expect(screen.getByRole("link", { name: "Home" }).getAttribute("href")).toBe("/");
  expect(screen.getByRole("link", { name: "Upload" }).getAttribute("href")).toBe("/upload");
  expect(screen.getByRole("link", { name: "Jobs" }).getAttribute("href")).toBe("/jobs");
});

test("nav marks the active route with aria-current", () => {
  render(<SiteNavLinks pathname="/" />);
  expect(screen.getByRole("link", { name: "Home" }).getAttribute("aria-current")).toBe("page");
  expect(screen.getByRole("link", { name: "Upload" }).getAttribute("aria-current")).toBeNull();
  expect(screen.getByRole("link", { name: "Jobs" }).getAttribute("aria-current")).toBeNull();
  cleanup();

  render(<SiteNavLinks pathname="/resumes/abc123/matches" />);
  expect(screen.getByRole("link", { name: "Home" }).getAttribute("aria-current")).toBeNull();
  expect(screen.getByRole("link", { name: "Upload" }).getAttribute("aria-current")).toBe("page");
  expect(screen.getByRole("link", { name: "Jobs" }).getAttribute("aria-current")).toBeNull();
  cleanup();

  render(<SiteNavLinks pathname="/jobs/42" />);
  expect(screen.getByRole("link", { name: "Home" }).getAttribute("aria-current")).toBeNull();
  expect(screen.getByRole("link", { name: "Upload" }).getAttribute("aria-current")).toBeNull();
  expect(screen.getByRole("link", { name: "Jobs" }).getAttribute("aria-current")).toBe("page");
});

test("footer renders source note and navigation links", () => {
  render(<SiteFooter />);
  expect(screen.getByText(/Greenhouse boards/i)).toBeDefined();
  expect(screen.getByRole("link", { name: "Home" }).getAttribute("href")).toBe("/");
  expect(screen.getByRole("link", { name: "Upload" }).getAttribute("href")).toBe("/upload");
  expect(screen.getByRole("link", { name: "Jobs" }).getAttribute("href")).toBe("/jobs");
});
