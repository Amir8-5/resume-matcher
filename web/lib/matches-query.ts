// Query parameter parsing for /api/resumes/[id]/matches. Pure functions so they
// can be tested without Next.js server-only imports.

import { LOCATION_MAX_LENGTH, parseId } from "./jobs-query";

export const MAX_MATCH_LIMIT = 200;

export type MatchQuery = {
  company?: number;
  location?: string;
  posted_after?: string; // YYYY-MM-DD
  limit?: number;
};

export type MatchQueryParseResult =
  | { ok: true; query: MatchQuery }
  | { ok: false; message: string };

function isIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(value);
}

/**
 * Parse search params for the matches route handler. Empty values are omitted;
 * malformed non-empty values return a clean error message for a 400 response.
 */
export function parseMatchSearchParams(params: URLSearchParams): MatchQueryParseResult {
  const query: MatchQuery = {};

  const companyRaw = params.get("company")?.trim();
  if (companyRaw) {
    const company = parseId(companyRaw);
    if (company === null) return { ok: false, message: "Invalid company filter." };
    query.company = company;
  }

  const locationRaw = params.get("location")?.trim();
  if (locationRaw) {
    if (locationRaw.length > LOCATION_MAX_LENGTH) {
      return {
        ok: false,
        message: `Location filter can be at most ${LOCATION_MAX_LENGTH} characters.`,
      };
    }
    query.location = locationRaw;
  }

  const postedAfterRaw = params.get("posted_after")?.trim();
  if (postedAfterRaw) {
    if (!isIsoDate(postedAfterRaw)) {
      return { ok: false, message: "Invalid posted_after date (use YYYY-MM-DD)." };
    }
    query.posted_after = postedAfterRaw;
  }

  const limitRaw = params.get("limit")?.trim();
  if (limitRaw) {
    if (!/^\d+$/.test(limitRaw)) {
      return { ok: false, message: `Limit must be between 1 and ${MAX_MATCH_LIMIT}.` };
    }
    const limit = Number(limitRaw);
    if (limit < 1 || limit > MAX_MATCH_LIMIT) {
      return { ok: false, message: `Limit must be between 1 and ${MAX_MATCH_LIMIT}.` };
    }
    query.limit = limit;
  }

  return { ok: true, query };
}
