import { describe, expect, it } from "vitest";

import { MAX_JSON_BYTES, readBody, readJson } from "./request-body";

/** A request whose body arrives in chunks, without a Content-Length. */
function chunked(chunkBytes: number, chunks: number): { request: Request; sent: () => number } {
  let sent = 0;
  const body = new ReadableStream<Uint8Array>({
    pull(controller) {
      if (sent === chunks) return controller.close();
      sent += 1;
      controller.enqueue(new Uint8Array(chunkBytes));
    },
  });
  const init = { method: "POST", body, duplex: "half" } as RequestInit;
  return { request: new Request("http://test/", init), sent: () => sent };
}

describe("readBody", () => {
  it("joins the chunks of a body within the limit", async () => {
    expect((await readBody(chunked(10, 3).request, 30))?.byteLength).toBe(30);
  });

  it("stops reading a chunked body once it passes the limit", async () => {
    const { request, sent } = chunked(10, 1000);
    expect(await readBody(request, 25)).toBeNull();
    expect(sent()).toBeLessThan(10);
  });

  it("refuses a declared length over the limit without reading", async () => {
    const request = new Request("http://test/", {
      method: "POST",
      body: "x",
      headers: { "Content-Length": "26" },
    });
    expect(await readBody(request, 25)).toBeNull();
  });
});

describe("readJson", () => {
  it("parses JSON, and throws on anything else or anything too large", async () => {
    const post = (body: string) => new Request("http://test/", { method: "PATCH", body });
    expect(await readJson(post('{"text":"Zoë 🚀"}'))).toEqual({ text: "Zoë 🚀" });
    await expect(readJson(post("not json"))).rejects.toThrow();
    await expect(readJson(chunked(MAX_JSON_BYTES, 2).request)).rejects.toThrow("too large");
  });
});
