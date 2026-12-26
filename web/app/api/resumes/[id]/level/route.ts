import { type Level, setLevel } from "@/lib/api/resumes";
import { toResponse } from "@/lib/api/result";
import { readJson } from "@/lib/request-body";

export async function PATCH(request: Request, ctx: RouteContext<"/api/resumes/[id]/level">) {
  const { id } = await ctx.params;
  let level: Level | null;
  try {
    ({ level } = (await readJson(request)) as { level: Level | null });
  } catch {
    return toResponse({
      ok: false,
      status: 400,
      error: { code: "bad_request", message: "Send the level as JSON." },
      retryAfter: null,
    });
  }
  // The API validates the value; this only forwards it.
  return toResponse(await setLevel(id, level));
}
