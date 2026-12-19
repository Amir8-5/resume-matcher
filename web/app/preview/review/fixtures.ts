// Provisional: replace with generated API types

export type SeniorityLevel = "intern" | "new_grad" | "junior" | "mid" | "senior" | "staff_plus";

export type ResumeSectionKind = "experience" | "projects" | "skills" | "education";

export type ResumeBullet = {
  id: string;
  text: string;
};

export type ResumeSection = {
  kind: ResumeSectionKind;
  label: string;
  bullets: ResumeBullet[];
};

export type SeniorityEstimate = {
  detectedLevel: SeniorityLevel;
  summary: string;
};

export type ParsedResume = {
  resumeId: string;
  fileName: string;
  pageCount: number;
  seniority: SeniorityEstimate;
  sections: ResumeSection[];
};

export const SENIORITY_OPTIONS: readonly { value: SeniorityLevel; label: string }[] = [
  { value: "intern", label: "Intern" },
  { value: "new_grad", label: "New grad" },
  { value: "junior", label: "Junior" },
  { value: "mid", label: "Mid" },
  { value: "senior", label: "Senior" },
  { value: "staff_plus", label: "Staff+" },
] as const;

export function seniorityLabel(level: SeniorityLevel): string {
  return SENIORITY_OPTIONS.find((option) => option.value === level)?.label ?? level;
}

export const SAMPLE_PARSED_RESUME: ParsedResume = {
  resumeId: "res_sample_01",
  fileName: "Maya_Chen_Resume_2026.pdf",
  pageCount: 1,
  seniority: {
    detectedLevel: "new_grad",
    summary: "2026 grad, 1.5 years of internships",
  },
  sections: [
    {
      kind: "experience",
      label: "Experience",
      bullets: [
        {
          id: "exp-1",
          text: "Built Python and FastAPI ingestion endpoints for merchant payout reconciliation, cutting batch retry failures by 38% across PostgreSQL jobs.",
        },
        {
          id: "exp-2",
          text: "Shipped TypeScript and React account activity filters with cursor pagination and automated Vitest coverage for 180k monthly active users.",
        },
        {
          id: "exp-3",
          text: "Optimized slow SQL queries and added composite indexes on a 40M-row ledger table, reducing p95 latency from 640 ms to 95 ms.",
        },
      ],
    },
    {
      kind: "projects",
      label: "Projects",
      bullets: [
        {
          id: "proj-1",
          text: "Built a Redis-backed background job runner in Python with structured logging, dead-letter retries, and Docker Compose integration tests.",
        },
        {
          id: "proj-2",
          text: "Implemented semantic document search over technical RFCs using sentence embeddings and pgvector cosine similarity.",
        },
      ],
    },
    {
      kind: "skills",
      label: "Skills",
      bullets: [
        {
          id: "skill-1",
          text: "Languages: Python, TypeScript, SQL, C++, Go",
        },
        {
          id: "skill-2",
          text: "Backend & Web: FastAPI, PostgreSQL, Redis, React, Next.js, Docker, GitHub Actions",
        },
      ],
    },
    {
      kind: "education",
      label: "Education",
      bullets: [
        {
          id: "edu-1",
          text: "B.Sc. in Computer Science, University of Waterloo — expected April 2026 (4 co-op terms completed).",
        },
      ],
    },
  ],
};
