import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { SAMPLE_MATCHES } from "./fixtures";
import { MatchesScreen } from "./matches-screen";

afterEach(cleanup);

test("renders ranked matches with scores, level hints, and initial detail view", () => {
  render(<MatchesScreen fixture={SAMPLE_MATCHES} />);
  const list = screen.getByRole("list", { name: "Ranked job matches" });
  expect(within(list).getAllByRole("listitem")).toHaveLength(5);
  expect(within(list).getByText("91%")).toBeDefined();
  expect(within(list).getByText("Listed as Mid · above your New grad profile")).toBeDefined();

  const detail = screen.getByRole("article", {
    name: "Software Engineer, Backend (New Grad) match breakdown",
  });
  expect(within(detail).getByText("91% match")).toBeDefined();
  expect(within(detail).getAllByText("Must-have").length).toBeGreaterThan(0);
  expect(within(detail).getByText("No evidence of Kafka or event streaming")).toBeDefined();
  const externalLink = within(detail).getByRole("link", { name: /View original posting/ });
  expect(externalLink.getAttribute("href")).toBe(
    "https://boards.greenhouse.io/wealthsimple/jobs/1042",
  );
  expect(externalLink.getAttribute("target")).toBe("_blank");
});

test("selecting another match updates the matched pairs and gaps", () => {
  render(<MatchesScreen fixture={SAMPLE_MATCHES} />);
  fireEvent.click(screen.getByRole("button", { name: /Software Engineer, Applied Search/ }));

  const detail = screen.getByRole("article", {
    name: "Software Engineer, Applied Search match breakdown",
  });
  expect(within(detail).getByText("No evidence of Kubernetes")).toBeDefined();
  expect(
    within(detail).getByText(/Implemented semantic document search over technical RFCs/),
  ).toBeDefined();
});

test("filters by location, remote, seniority, and posted within", () => {
  render(<MatchesScreen fixture={SAMPLE_MATCHES} />);

  fireEvent.change(screen.getByLabelText("Remote"), { target: { value: "remote" } });
  expect(
    within(screen.getByRole("list", { name: "Ranked job matches" })).getAllByRole("listitem"),
  ).toHaveLength(2);

  fireEvent.change(screen.getByLabelText("Posted within"), { target: { value: "14" } });
  expect(
    within(screen.getByRole("list", { name: "Ranked job matches" })).getAllByRole("listitem"),
  ).toHaveLength(1);

  fireEvent.change(screen.getByLabelText("Location"), { target: { value: "Calgary" } });
  expect(screen.getByText("No matched postings fit these filters.")).toBeDefined();

  fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
  expect(
    within(screen.getByRole("list", { name: "Ranked job matches" })).getAllByRole("listitem"),
  ).toHaveLength(5);
});
