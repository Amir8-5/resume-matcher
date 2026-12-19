import "server-only";

import type { MatchQuery } from "../matches-query";
import { api } from "./client";
import { failure, type ApiResult } from "./result";
import type { components } from "./schema";

export type MatchItem = components["schemas"]["MatchItem"];
export type MatchListResponse = components["schemas"]["MatchListResponse"];

// Matches depend on a single resume in Redis (which can be edited or expire), so
// nothing here is cached. Errors return as ApiResult for the route handler.
const TIMEOUT_MS = 5000;

export async function getResumeMatches(
  id: string,
  query: MatchQuery = {},
): Promise<ApiResult<MatchListResponse>> {
  try {
    const { data, error, response } = await api.GET("/api/v1/resumes/{resume_id}/matches", {
      params: { path: { resume_id: id }, query },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (response.ok) return { ok: true, status: 200, data: data as MatchListResponse };
    return failure(response, error);
  } catch {
    return failure(undefined, undefined);
  }
}
