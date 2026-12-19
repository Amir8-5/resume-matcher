import { getResumeMatches } from "@/lib/api/matches";
import { toResponse } from "@/lib/api/result";
import { parseMatchSearchParams } from "@/lib/matches-query";

export async function GET(
  request: Request,
  ctx: RouteContext<"/api/resumes/[id]/matches">,
) {
  const { id } = await ctx.params;
  const parsed = parseMatchSearchParams(new URL(request.url).searchParams);
  if (!parsed.ok) {
    return toResponse({
      ok: false,
      status: 400,
      error: { code: "bad_request", message: parsed.message },
      retryAfter: null,
    });
  }
  return toResponse(await getResumeMatches(id, parsed.query));
}
