import { describe, expect, it } from "vitest";

import { errorFrom, failure, toResponse } from "./result";

describe("errorFrom", () => {
  it("passes the API's code and message through", () => {
    expect(errorFrom(429, { error: { code: "busy", message: "Try again." } })).toEqual({
      code: "busy",
      message: "Try again.",
    });
  });

  it("maps FastAPI validation errors and unknown bodies", () => {
    expect(errorFrom(422, { detail: [] }).code).toBe("invalid");
    expect(errorFrom(400, "oops").code).toBe("unavailable");
  });
});

describe("failure", () => {
  it("keeps 4xx status and Retry-After", () => {
    const response = new Response(null, { status: 429, headers: { "Retry-After": "30" } });
    const result = failure(response, { error: { code: "busy", message: "Busy." } });
    expect(result).toEqual({
      ok: false,
      status: 429,
      error: { code: "busy", message: "Busy." },
      retryAfter: "30",
    });
  });

  it("turns API 5xx into 502 and no response into 503", () => {
    expect(failure(new Response(null, { status: 500 }), null).status).toBe(502);
    expect(failure(undefined, undefined).status).toBe(503);
  });
});

describe("toResponse", () => {
  it("sends data, 204s and errors", async () => {
    const ok = toResponse({ ok: true, status: 202, data: { id: "a", status: "queued" } });
    expect(ok.status).toBe(202);
    expect(ok.headers.get("Cache-Control")).toBe("no-store");
    expect(await ok.json()).toEqual({ id: "a", status: "queued" });

    expect(toResponse({ ok: true, status: 204, data: undefined }).status).toBe(204);

    const err = toResponse({
      ok: false,
      status: 429,
      error: { code: "busy", message: "Busy." },
      retryAfter: "30",
    });
    expect(err.status).toBe(429);
    expect(err.headers.get("Retry-After")).toBe("30");
    expect(await err.json()).toEqual({ error: { code: "busy", message: "Busy." } });
  });
});
