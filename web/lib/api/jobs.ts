import "server-only";

import { cacheLife } from "next/cache";

import { PAGE_SIZE, type JobsQuery } from "@/lib/jobs-query";

import { api } from "./client";
import type { components } from "./schema";

export type JobListItem = components["schemas"]["JobListItem"];
export type CompanyFilter = components["schemas"]["CompanyFilter"];
export type Job = components["schemas"]["JobDetail"];

export type JobsPage =
  | { kind: "page"; items: JobListItem[]; nextCursor: string | null }
  | { kind: "invalid-cursor" };

const TIMEOUT_MS = 5000;

// Jobs only change when ingestion runs, so results are cached briefly ("minutes":
// refreshed after 1 minute in the background, dropped after 1 hour). Both functions
// throw when the API can't answer, so a failure is never cached; callers catch it.
// Call them only from a component that has read searchParams: anything cached
// outside that is prerendered at build time, when the API isn't running.

export async function listJobs(query: JobsQuery): Promise<JobsPage> {
  "use cache";
  cacheLife("minutes");
  const { data, response } = await api.GET("/api/v1/jobs", {
    params: { query: { ...query, limit: PAGE_SIZE } },
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (data) return { kind: "page", items: data.items, nextCursor: data.next_cursor };
  // 400 means the cursor didn't decode: an old or hand-edited link, not an outage.
  if (response.status === 400) return { kind: "invalid-cursor" };
  throw new Error(`GET /api/v1/jobs returned ${response.status}`);
}

/** One job, or null if it doesn't exist or isn't Canadian. Closed jobs are returned. */
export async function getJob(id: number): Promise<Job | null> {
  "use cache";
  cacheLife("minutes");
  const { data, response } = await api.GET("/api/v1/jobs/{job_id}", {
    params: { path: { job_id: id } },
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (data) return data;
  if (response.status === 404) return null;
  throw new Error(`GET /api/v1/jobs/${id} returned ${response.status}`);
}

export async function listCompanies(): Promise<CompanyFilter[]> {
  "use cache";
  cacheLife("minutes");
  const { data, response } = await api.GET("/api/v1/meta/filters", {
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!data) throw new Error(`GET /api/v1/meta/filters returned ${response.status}`);
  return data.companies;
}
