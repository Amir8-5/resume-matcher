// Client-safe schema types and pure helpers for the live Upload, Review, and
// Matches flows. Never import server-only modules here.

import type { ApiErrorBody } from "./api/result";
import type { components } from "./api/schema";

export type Resume = components["schemas"]["ResumeOut"];
export type ResumeBullet = components["schemas"]["BulletOut"];
export type BulletInput = components["schemas"]["BulletIn"];
export type UploadAccepted = components["schemas"]["UploadAccepted"];
export type MatchItem = components["schemas"]["MatchItem"];
export type MatchListResponse = components["schemas"]["MatchListResponse"];
export type MatchDetail = components["schemas"]["MatchDetail"];
export type EvidenceBullet = components["schemas"]["EvidenceBullet"];
export type RequirementKind = MatchDetail["matched"][number]["kind"];
export type CompanyFilter = components["schemas"]["CompanyFilter"];

export type Level = NonNullable<Resume["level"]>;

export type ResumeStatus = Resume["status"];
export type ResumeSectionKind = ResumeBullet["section"];

export const MAX_UPLOAD_BYTES = 2 * 1024 * 1024;
export const MAX_UPLOAD_PAGES = 3;
export const MAX_BULLETS = 80;
export const MAX_BULLET_CHARS = 500;
export const MAX_ENTRY_CHARS = 200;

export const ACCEPTED_EXTENSIONS = [".pdf", ".docx"] as const;
export const ACCEPTED_MIME_TYPES = [
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
] as const;

export const SECTION_ORDER: readonly ResumeSectionKind[] = [
  "experience",
  "projects",
  "skills",
  "education",
  "summary",
  "other",
] as const;

export const SECTION_META: Record<ResumeSectionKind, { label: string; embedded: boolean }> = {
  experience: { label: "Experience", embedded: true },
  projects: { label: "Projects", embedded: true },
  skills: { label: "Skills", embedded: true },
  education: { label: "Education", embedded: false },
  summary: { label: "Summary", embedded: false },
  other: { label: "Other", embedded: false },
};

export type BulletSectionGroup = {
  kind: ResumeSectionKind;
  label: string;
  embedded: boolean;
  bullets: ResumeBullet[];
};

export function groupBulletsBySection(bullets: ResumeBullet[]): BulletSectionGroup[] {
  const bySection = new Map<ResumeSectionKind, ResumeBullet[]>();
  for (const bullet of bullets) {
    const list = bySection.get(bullet.section);
    if (list) {
      list.push(bullet);
    } else {
      bySection.set(bullet.section, [bullet]);
    }
  }
  const groups: BulletSectionGroup[] = [];
  for (const kind of SECTION_ORDER) {
    const list = bySection.get(kind);
    if (list && list.length > 0) {
      groups.push({
        kind,
        label: SECTION_META[kind].label,
        embedded: SECTION_META[kind].embedded,
        bullets: list,
      });
    }
  }
  return groups;
}

export function toBulletInputs(bullets: ResumeBullet[]): BulletInput[] {
  return bullets.map((bullet) => ({
    id: bullet.id,
    section: bullet.section,
    text: bullet.text,
    entry: bullet.entry,
  }));
}

export function isSupportedUploadFile(file: File): boolean {
  const lower = file.name.toLowerCase();
  const hasValidExt = ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext));
  const hasValidMime =
    file.type !== "" && (ACCEPTED_MIME_TYPES as readonly string[]).includes(file.type);
  return hasValidExt || hasValidMime;
}

export function formatBytes(bytes: number): string {
  if (bytes >= 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function formatRetryMinutes(seconds: number): string {
  const minutes = Math.max(1, Math.ceil(seconds / 60));
  return minutes === 1 ? "1 minute" : `${minutes} minutes`;
}

export function formatExpiry(seconds: number | null): string | null {
  if (seconds === null || seconds < 0) return null;
  if (seconds < 60) return "Expires in less than a minute";
  const minutes = Math.ceil(seconds / 60);
  return minutes === 1 ? "Expires in about 1 minute" : `Expires in about ${minutes} minutes`;
}

export const LEVEL_OPTIONS: readonly { value: Level; label: string }[] = [
  { value: "intern", label: "Intern" },
  { value: "new_grad", label: "New grad" },
  { value: "junior", label: "Junior" },
  { value: "mid", label: "Mid" },
  { value: "senior", label: "Senior" },
  { value: "staff_plus", label: "Staff+ or manager" },
];

export function levelLabel(level: Level): string {
  return LEVEL_OPTIONS.find((option) => option.value === level)?.label ?? level;
}

/** "Senior · asks for 5+ years · above your level"; null when the posting says nothing. */
export function describeLevel(
  item: Pick<MatchItem, "level" | "min_years" | "level_gap" | "missing_degree">,
): string | null {
  const parts = [
    item.level && levelLabel(item.level),
    item.min_years && `asks for ${item.min_years}+ ${item.min_years === 1 ? "year" : "years"}`,
    item.level_gap && `${item.level_gap} your level`,
    item.missing_degree && `for ${item.missing_degree === "phd" ? "PhD" : "Master's"} students`,
  ].filter(Boolean);
  return parts.length > 0 ? parts.join(" · ") : null;
}

export type SkillSummary = { count: string; caption: string; strong: boolean };

/** How many named skills the resume shows; null when the posting names none. */
export function summarizeSkills(item: Pick<MatchItem, "must" | "nice">): SkillSummary | null {
  const useMust = item.must.total > 0;
  const { covered, total } = useMust ? item.must : item.nice;
  if (total === 0) return null;
  return {
    count: `${covered} of ${total}`,
    caption: useMust ? "must-have skills" : "nice-to-have skills",
    strong: useMust && covered / total >= 0.75,
  };
}

/** ISO YYYY-MM-DD cutoff N days before `now` (UTC). Call only in client handlers or after Suspense. */
export function postedAfterIsoDate(days: number, now: Date = new Date()): string {
  const cutoff = new Date(now.getTime() - days * 86_400_000);
  return cutoff.toISOString().slice(0, 10);
}

export function isWebUrl(url: string): boolean {
  return /^https?:\/\//i.test(url);
}

export function extractApiError(body: unknown, fallbackMessage: string): ApiErrorBody {
  const err = (body as { error?: Partial<ApiErrorBody> } | null)?.error;
  if (err && typeof err.code === "string" && typeof err.message === "string") {
    return { code: err.code, message: err.message };
  }
  return { code: "unknown", message: fallbackMessage };
}
