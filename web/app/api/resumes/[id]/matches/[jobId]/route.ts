import { getMatchDetail } from "@/lib/api/matches";
import { toResponse } from "@/lib/api/result";
import { parseId } from "@/lib/jobs-query";

export async function GET(
  _request: Request,
  ctx: RouteContext<"/api/resumes/[id]/matches/[jobId]">,
) {
  const { id, jobId } = await ctx.params;
  const job = parseId(jobId);
  if (job === null) {
    return toResponse({
      ok: false,
      status: 400,
      error: { code: "bad_request", message: "Invalid job id." },
      retryAfter: null,
    });
  }
  return toResponse(await getMatchDetail(id, job));
}
