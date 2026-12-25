import { afterEach, expect, test, vi } from "vitest";

const get = vi.hoisted(() => vi.fn());
vi.mock("next/server", () => ({ connection: async () => {} }));
vi.mock("@/lib/api/client", () => ({ api: { GET: get } }));

import { GET } from "./route";

afterEach(() => get.mockReset());

test("is ok when the API is ready", async () => {
  get.mockResolvedValue({ response: new Response(null, { status: 200 }) });
  const res = await GET();
  expect(res.status).toBe(200);
  expect(await res.json()).toEqual({ status: "ok" });
});

test("is 503, without details, when a part is down or the API doesn't answer", async () => {
  get.mockResolvedValueOnce({ response: new Response('{"worker":false}', { status: 503 }) });
  get.mockRejectedValueOnce(new TypeError("fetch failed"));
  for (let i = 0; i < 2; i++) {
    const res = await GET();
    expect(res.status).toBe(503);
    expect(await res.json()).toEqual({ status: "unavailable" });
  }
});
