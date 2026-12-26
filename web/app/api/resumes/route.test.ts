// @vitest-environment node
import { afterEach, expect, test, vi } from "vitest";

const uploadResume = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/resumes", () => ({ MAX_UPLOAD_BYTES: 2 * 1024 * 1024, uploadResume }));

import { POST } from "./route";

afterEach(() => uploadResume.mockReset());

function post(body: BodyInit): Request {
  return new Request("http://test/api/resumes", { method: "POST", body });
}

test("passes the file on and keeps the answer out of caches", async () => {
  uploadResume.mockResolvedValue({ ok: true, status: 202, data: { id: "a", status: "queued" } });
  const form = new FormData();
  form.append("file", new File(["%PDF-1.4 é"], "resume.pdf"));

  const res = await POST(post(form));

  expect(res.status).toBe(202);
  expect(res.headers.get("Cache-Control")).toBe("no-store");
  const [file, name] = uploadResume.mock.calls[0];
  expect(name).toBe("resume.pdf");
  expect(await file.text()).toBe("%PDF-1.4 é");
});

test("refuses a chunked upload over the limit before it reaches the API", async () => {
  let sent = 0;
  const endless = new ReadableStream<Uint8Array>({
    pull(controller) {
      sent += 1;
      controller.enqueue(new Uint8Array(256 * 1024));
    },
  });
  const init = {
    method: "POST",
    body: endless,
    duplex: "half",
    headers: { "Content-Type": "multipart/form-data; boundary=x" },
  } as RequestInit;

  const res = await POST(new Request("http://test/api/resumes", init));

  expect(res.status).toBe(413);
  expect(sent).toBeLessThan(20);
  expect(uploadResume).not.toHaveBeenCalled();
});

test("asks for a file when there is none", async () => {
  expect((await POST(post("hello"))).status).toBe(400);
});
