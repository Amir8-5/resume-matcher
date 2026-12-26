import { editBullets, type BulletInput } from "@/lib/api/resumes";
import { toResponse } from "@/lib/api/result";
import { readJson } from "@/lib/request-body";

export async function PATCH(request: Request, ctx: RouteContext<"/api/resumes/[id]/bullets">) {
  const { id } = await ctx.params;
  let bullets: BulletInput[];
  try {
    ({ bullets } = (await readJson(request)) as { bullets: BulletInput[] });
  } catch {
    return toResponse({
      ok: false,
      status: 400,
      error: { code: "bad_request", message: "Send the bullets as JSON." },
      retryAfter: null,
    });
  }
  // The API validates the list itself; this only forwards it.
  return toResponse(await editBullets(id, bullets));
}
