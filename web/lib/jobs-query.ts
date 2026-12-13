// The /jobs page's URL state: filters and the pagination cursor. Pure functions, so they
// work on the server, in the browser and in tests.

export const PAGE_SIZE = 25;
export const LOCATION_MAX_LENGTH = 100; // the API rejects longer location filters
const INT32_MAX = 2_147_483_647; // ids are Postgres integers

export type JobsQuery = {
  company?: number;
  location?: string;
  posted_after?: string; // YYYY-MM-DD
  cursor?: string;
};

export type SearchParams = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

/** A database id from the URL: digits only, 1 to 2^31-1. Anything else is null. */
export function parseId(value: string | undefined): number | null {
  if (!value || !/^\d+$/.test(value)) return null;
  const id = Number(value);
  return id >= 1 && id <= INT32_MAX ? id : null;
}

function isIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  // Rejects dates that roll over, such as 2026-02-30.
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(value);
}

/**
 * Reads the filters from the URL and drops values the API would reject, so a
 * hand-edited URL still shows a page. A form submits empty fields as `?company=`,
 * which means "no filter".
 */
export function parseJobsQuery(params: SearchParams): JobsQuery {
  const query: JobsQuery = {};

  const company = parseId(first(params.company)?.trim());
  if (company !== null) query.company = company;

  const location = first(params.location)?.trim();
  if (location) query.location = location.slice(0, LOCATION_MAX_LENGTH);

  const postedAfter = first(params.posted_after)?.trim();
  if (postedAfter && isIsoDate(postedAfter)) query.posted_after = postedAfter;

  const cursor = first(params.cursor);
  if (cursor) query.cursor = cursor;

  return query;
}

/** The query without its cursor: the first page of the same filters. */
export function withoutCursor(query: JobsQuery): JobsQuery {
  const filters = { ...query };
  delete filters.cursor;
  return filters;
}

export function hasFilters(query: JobsQuery): boolean {
  return Object.keys(withoutCursor(query)).length > 0;
}

/** The /jobs URL for a query, e.g. /jobs?company=3&cursor=abc. */
export function jobsHref(query: JobsQuery): string {
  const params = new URLSearchParams();
  if (query.company !== undefined) params.set("company", String(query.company));
  if (query.location) params.set("location", query.location);
  if (query.posted_after) params.set("posted_after", query.posted_after);
  if (query.cursor) params.set("cursor", query.cursor);
  const search = params.toString();
  return search ? `/jobs?${search}` : "/jobs";
}
