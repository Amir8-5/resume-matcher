// Public health check for the uptime monitor. Says only whether the site works; which
// part is down is in the API's /readyz, which isn't reachable from outside.
import { connection } from "next/server";

import { api } from "@/lib/api/client";

const TIMEOUT_MS = 5000;

export async function GET(): Promise<Response> {
  await connection();
  let ok = false;
  try {
    const { response } = await api.GET("/api/v1/readyz", {
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    ok = response.ok;
  } catch {
    // The API isn't reachable.
  }
  return Response.json(
    { status: ok ? "ok" : "unavailable" },
    { status: ok ? 200 : 503, headers: { "Cache-Control": "no-store" } },
  );
}
