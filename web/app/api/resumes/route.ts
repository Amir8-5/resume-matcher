// Browser → Next → API for resume uploads: the API is only reachable server-side.
import { MAX_UPLOAD_BYTES, uploadResume } from "@/lib/api/resumes";
import { toResponse } from "@/lib/api/result";

export async function POST(request: Request): Promise<Response> {
  const length = Number(request.headers.get("content-length") ?? 0);
  if (length > MAX_UPLOAD_BYTES + 64 * 1024) {
    return toResponse({
      ok: false,
      status: 413,
      error: { code: "too_large", message: "The file is too large; the limit is 2 MB." },
      retryAfter: null,
    });
  }
  let file: FormDataEntryValue | null = null;
  try {
    file = (await request.formData()).get("file");
  } catch {
    // Not multipart.
  }
  if (!(file instanceof File)) {
    return toResponse({
      ok: false,
      status: 400,
      error: { code: "bad_request", message: "Choose a resume file to upload." },
      retryAfter: null,
    });
  }
  return toResponse(await uploadResume(file, file.name));
}
