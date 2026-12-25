import "server-only";

import { headers } from "next/headers";

import { visitorHeaders } from "../visitor";
import { api } from "./client";
import { failure, type ApiResult } from "./result";
import type { components } from "./schema";

export type Resume = components["schemas"]["ResumeOut"];
export type ResumeBullet = components["schemas"]["BulletOut"];
export type BulletInput = components["schemas"]["BulletIn"];
export type Level = NonNullable<Resume["level"]>;
export type UploadAccepted = components["schemas"]["UploadAccepted"];

// Resumes change while they are parsed and edited, and each belongs to one person:
// nothing here is cached. Every function returns a result instead of throwing, so
// route handlers can pass the API's status and message straight to the browser. Each call
// also says which visitor it is for, because the API limits requests per visitor.

const TIMEOUT_MS = 5000;
const UPLOAD_TIMEOUT_MS = 15000;

export const MAX_UPLOAD_BYTES = 2 * 1024 * 1024;

async function call<T>(
  request: (
    visitor: Record<string, string>,
  ) => Promise<{ data?: T; error?: unknown; response: Response }>,
  okStatus: number,
): Promise<ApiResult<T>> {
  // Outside the try: Next interrupts prerendering by throwing from headers().
  const visitor = visitorHeaders(await headers());
  try {
    const { data, error, response } = await request(visitor);
    if (response.ok) return { ok: true, status: okStatus, data: data as T };
    return failure(response, error);
  } catch {
    // Network error or timeout: the API isn't reachable.
    return failure(undefined, undefined);
  }
}

/** Queue a resume (PDF or DOCX) for parsing; poll getResume until ready or failed. */
export function uploadResume(file: Blob, filename: string): Promise<ApiResult<UploadAccepted>> {
  const form = new FormData();
  form.append("file", file, filename);
  return call(
    (visitor) =>
      api.POST("/api/v1/resumes", {
        // The generated type says string; openapi-fetch sends FormData as multipart.
        body: form as unknown as { file: string },
        headers: visitor,
        signal: AbortSignal.timeout(UPLOAD_TIMEOUT_MS),
      }),
    202,
  );
}

export function getResume(id: string): Promise<ApiResult<Resume>> {
  return call(
    (visitor) =>
      api.GET("/api/v1/resumes/{resume_id}", {
        params: { path: { resume_id: id } },
        headers: visitor,
        signal: AbortSignal.timeout(TIMEOUT_MS),
      }),
    200,
  );
}

/** Replace the bullets (full list, in order); changed ones are re-embedded. */
export function editBullets(id: string, bullets: BulletInput[]): Promise<ApiResult<Resume>> {
  return call(
    (visitor) =>
      api.PATCH("/api/v1/resumes/{resume_id}/bullets", {
        params: { path: { resume_id: id } },
        body: { bullets },
        headers: visitor,
        signal: AbortSignal.timeout(TIMEOUT_MS),
      }),
    202,
  );
}

/** Choose the level jobs are ranked for; null goes back to the detected one. */
export function setLevel(id: string, level: Level | null): Promise<ApiResult<Resume>> {
  return call(
    (visitor) =>
      api.PATCH("/api/v1/resumes/{resume_id}/level", {
        params: { path: { resume_id: id } },
        body: { level },
        headers: visitor,
        signal: AbortSignal.timeout(TIMEOUT_MS),
      }),
    200,
  );
}

export function deleteResume(id: string): Promise<ApiResult<undefined>> {
  return call(
    (visitor) =>
      api.DELETE("/api/v1/resumes/{resume_id}", {
        params: { path: { resume_id: id } },
        headers: visitor,
        signal: AbortSignal.timeout(TIMEOUT_MS),
      }),
    204,
  );
}
