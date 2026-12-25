import { describe, expect, it } from "vitest";

import { visitorHeaders } from "./visitor";

describe("visitorHeaders", () => {
  it("passes on the address Cloudflare reports", () => {
    expect(visitorHeaders(new Headers({ "CF-Connecting-IP": "203.0.113.7" }))).toEqual({
      "X-Client-IP": "203.0.113.7",
    });
  });

  it("ignores headers a visitor could set themselves", () => {
    const forged = new Headers({ "X-Forwarded-For": "198.51.100.1", "X-Client-IP": "198.51.100.2" });
    expect(visitorHeaders(forged)).toEqual({});
  });
});
