import { deleteResume, getResume } from "@/lib/api/resumes";
import { toResponse } from "@/lib/api/result";

// Polled by the upload screen until status is ready or failed.
export async function GET(_request: Request, ctx: RouteContext<"/api/resumes/[id]">) {
  const { id } = await ctx.params;
  return toResponse(await getResume(id));
}

export async function DELETE(_request: Request, ctx: RouteContext<"/api/resumes/[id]">) {
  const { id } = await ctx.params;
  return toResponse(await deleteResume(id));
}
