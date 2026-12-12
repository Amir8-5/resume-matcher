import "server-only";

import createClient from "openapi-fetch";

import type { paths } from "./schema";

// Typed client for the FastAPI service. Paths include the /api/v1 prefix, e.g.
// api.GET("/api/v1/jobs/{job_id}", { params: { path: { job_id: 1 } } }).
// Server-only: API_INTERNAL_URL (http://api:8000 inside Compose) isn't reachable
// from the browser.
export const api = createClient<paths>({
  baseUrl: process.env.API_INTERNAL_URL ?? "http://localhost:8000",
});
