import { afterEach, expect, test } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { HealthStatus } from "./health-status";

afterEach(cleanup);

test("shows ok when the API is healthy", () => {
  render(<HealthStatus ok />);
  expect(screen.getByRole("status").textContent).toBe("API: ok");
});

test("shows unreachable when the API is down", () => {
  render(<HealthStatus ok={false} />);
  expect(screen.getByRole("status").textContent).toBe("API: unreachable");
});
