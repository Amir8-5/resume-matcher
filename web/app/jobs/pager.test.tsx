import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Pager } from "./pager";

afterEach(cleanup);

test("first page with more results: only Next", () => {
  render(<Pager nextHref="/jobs?cursor=b" firstHref={null} />);
  expect(screen.getByRole("link", { name: "Next page →" }).getAttribute("href")).toBe(
    "/jobs?cursor=b",
  );
  expect(screen.queryByRole("link", { name: /first page/ })).toBeNull();
});

test("later page: Next and Back to first page", () => {
  render(<Pager nextHref="/jobs?cursor=c" firstHref="/jobs?company=3" />);
  expect(screen.getByRole("link", { name: "← Back to first page" }).getAttribute("href")).toBe(
    "/jobs?company=3",
  );
  expect(screen.getByRole("link", { name: "Next page →" })).toBeDefined();
});

test("last page: only Back to first page", () => {
  render(<Pager nextHref={null} firstHref="/jobs" />);
  expect(screen.queryByRole("link", { name: "Next page →" })).toBeNull();
});

test("single page of results: no pager", () => {
  const { container } = render(<Pager nextHref={null} firstHref={null} />);
  expect(container.innerHTML).toBe("");
});
