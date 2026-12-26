// Reading request bodies with a size limit. Route handlers have none of their own, and
// Content-Length can't be relied on: it is missing when a body is sent in chunks.

/** Enough for the largest valid edit; the API has the same limit. */
export const MAX_JSON_BYTES = 1024 * 1024;

/** The whole body, or null as soon as it passes `maxBytes`. */
export async function readBody(
  request: Request,
  maxBytes: number,
): Promise<Uint8Array<ArrayBuffer> | null> {
  if (Number(request.headers.get("content-length") ?? 0) > maxBytes) return null;
  if (!request.body) return new Uint8Array();

  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > maxBytes) {
      await reader.cancel();
      return null;
    }
    chunks.push(value);
  }

  const body = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    body.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return body;
}

/** The body parsed as JSON. Throws when it isn't JSON or is over the limit. */
export async function readJson(request: Request): Promise<unknown> {
  const body = await readBody(request, MAX_JSON_BYTES);
  if (body === null) throw new RangeError("request body too large");
  return JSON.parse(new TextDecoder().decode(body));
}
