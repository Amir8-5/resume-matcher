// Turning API responses into results the route handlers pass on to the browser.
// Kept free of server-only imports so it can be unit tested.

export type ApiErrorBody = { code: string; message: string };

export type ApiResult<T> =
  | { ok: true; status: number; data: T }
  | { ok: false; status: number; error: ApiErrorBody; retryAfter: string | null };

const GENERIC: ApiErrorBody = {
  code: "unavailable",
  message: "The resume service isn't responding. Try again in a minute.",
};

/** The {error: {code, message}} body of a failed API call, or a generic one. */
export function errorFrom(status: number, body: unknown): ApiErrorBody {
  const error = (body as { error?: Partial<ApiErrorBody> } | null)?.error;
  if (error && typeof error.code === "string" && typeof error.message === "string") {
    return { code: error.code, message: error.message };
  }
  // FastAPI's own 422 ({detail: [...]}) when a request doesn't match the schema.
  if (status === 422) return { code: "invalid", message: "Some of that input isn't valid." };
  return GENERIC;
}

export function failure<T>(
  response: Response | undefined,
  body: unknown,
): ApiResult<T> {
  if (!response) return { ok: false, status: 503, error: GENERIC, retryAfter: null };
  const status = response.status >= 500 ? 502 : response.status;
  return {
    ok: false,
    status,
    error: response.status >= 500 ? GENERIC : errorFrom(response.status, body),
    retryAfter: response.headers.get("retry-after"),
  };
}

/** The Response a route handler sends to the browser for a result. */
export function toResponse<T>(result: ApiResult<T>): Response {
  // Resume text must not be kept by the browser or anything in between.
  const headers: Record<string, string> = { "Cache-Control": "no-store" };
  if (result.ok) {
    if (result.status === 204) return new Response(null, { status: 204, headers });
    return Response.json(result.data, { status: result.status, headers });
  }
  if (result.retryAfter) headers["Retry-After"] = result.retryAfter;
  return Response.json({ error: result.error }, { status: result.status, headers });
}
