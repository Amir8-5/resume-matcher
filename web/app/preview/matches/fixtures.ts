// Provisional: replace with generated API types

import type { SeniorityLevel } from "../review/fixtures";

export type WorkMode = "remote" | "hybrid" | "onsite";

export type RequirementPriority = "must" | "nice";

export type MatchedPair = {
  id: string;
  resumeSection: string;
  resumeBullet: string;
  requirement: string;
  priority: RequirementPriority;
};

export type RequirementGap = {
  id: string;
  summary: string;
  requirement: string;
  priority: RequirementPriority;
};

export type LevelComparison = {
  jobLevel: SeniorityLevel;
  resumeLevel: SeniorityLevel;
  hint: string | null;
};

export type MatchItem = {
  jobId: number;
  title: string;
  companyName: string;
  locationRaw: string;
  workMode: WorkMode;
  postedAt: string;
  url: string;
  score: number;
  level: LevelComparison;
  matchedPairs: MatchedPair[];
  gaps: RequirementGap[];
};

export type MatchesFixture = {
  referenceDate: string;
  resumeLevel: SeniorityLevel;
  items: MatchItem[];
};

export const SAMPLE_MATCHES: MatchesFixture = {
  referenceDate: "2026-12-14T12:00:00Z",
  resumeLevel: "new_grad",
  items: [
    {
      jobId: 1042,
      title: "Software Engineer, Backend (New Grad)",
      companyName: "Wealthsimple",
      locationRaw: "Toronto, ON",
      workMode: "hybrid",
      postedAt: "2026-12-12T15:00:00Z",
      url: "https://boards.greenhouse.io/wealthsimple/jobs/1042",
      score: 91,
      level: {
        jobLevel: "new_grad",
        resumeLevel: "new_grad",
        hint: null,
      },
      matchedPairs: [
        {
          id: "ws-m1",
          resumeSection: "Experience",
          resumeBullet:
            "Built Python and FastAPI ingestion endpoints for merchant payout reconciliation, cutting batch retry failures by 38% across PostgreSQL jobs.",
          requirement: "Build reliable backend APIs in Python or Ruby backed by PostgreSQL.",
          priority: "must",
        },
        {
          id: "ws-m2",
          resumeSection: "Experience",
          resumeBullet:
            "Optimized slow SQL queries and added composite indexes on a 40M-row ledger table, reducing p95 latency from 640 ms to 95 ms.",
          requirement: "Comfort debugging query performance and data integrity in relational ledgers.",
          priority: "must",
        },
        {
          id: "ws-m3",
          resumeSection: "Projects",
          resumeBullet:
            "Built a Redis-backed background job runner in Python with structured logging, dead-letter retries, and Docker Compose integration tests.",
          requirement: "Experience with asynchronous queues, retries, and containerized test suites.",
          priority: "must",
        },
        {
          id: "ws-m4",
          resumeSection: "Education",
          resumeBullet:
            "B.Sc. in Computer Science, University of Waterloo — expected April 2026 (4 co-op terms completed).",
          requirement: "Graduating in 2026 with internship or co-op production engineering experience.",
          priority: "nice",
        },
      ],
      gaps: [
        {
          id: "ws-g1",
          summary: "No evidence of Kafka or event streaming",
          requirement: "Familiarity with Kafka or event-driven financial pipelines is an asset.",
          priority: "nice",
        },
      ],
    },
    {
      jobId: 2018,
      title: "Full-Stack Software Engineer",
      companyName: "Faire",
      locationRaw: "Waterloo, ON",
      workMode: "hybrid",
      postedAt: "2026-12-10T18:00:00Z",
      url: "https://boards.greenhouse.io/faire/jobs/2018",
      score: 84,
      level: {
        jobLevel: "junior",
        resumeLevel: "new_grad",
        hint: "Listed as Junior · one step above New grad",
      },
      matchedPairs: [
        {
          id: "fr-m1",
          resumeSection: "Experience",
          resumeBullet:
            "Shipped TypeScript and React account activity filters with cursor pagination and automated Vitest coverage for 180k monthly active users.",
          requirement: "Strong TypeScript and React fundamentals with thorough frontend testing.",
          priority: "must",
        },
        {
          id: "fr-m2",
          resumeSection: "Experience",
          resumeBullet:
            "Built Python and FastAPI ingestion endpoints for merchant payout reconciliation, cutting batch retry failures by 38% across PostgreSQL jobs.",
          requirement: "Experience designing HTTP APIs and owning backend data models end to end.",
          priority: "must",
        },
        {
          id: "fr-m3",
          resumeSection: "Projects",
          resumeBullet:
            "Implemented semantic document search over technical RFCs using sentence embeddings and pgvector cosine similarity.",
          requirement: "Interest in search, ranking, or marketplace discovery systems.",
          priority: "nice",
        },
      ],
      gaps: [
        {
          id: "fr-g1",
          summary: "No evidence of Kotlin or JVM services",
          requirement: "Experience with Kotlin or Java backend services in production.",
          priority: "must",
        },
        {
          id: "fr-g2",
          summary: "No evidence of GraphQL schemas",
          requirement: "Prior experience building or consuming GraphQL APIs.",
          priority: "nice",
        },
      ],
    },
    {
      jobId: 3091,
      title: "Software Engineer, Applied Search",
      companyName: "Cohere",
      locationRaw: "Toronto, ON · Remote Canada",
      workMode: "remote",
      postedAt: "2026-12-06T16:00:00Z",
      url: "https://boards.greenhouse.io/cohere/jobs/3091",
      score: 79,
      level: {
        jobLevel: "new_grad",
        resumeLevel: "new_grad",
        hint: null,
      },
      matchedPairs: [
        {
          id: "co-m1",
          resumeSection: "Projects",
          resumeBullet:
            "Implemented semantic document search over technical RFCs using sentence embeddings and pgvector cosine similarity.",
          requirement: "Hands-on experience with embedding models, vector retrieval, or semantic search.",
          priority: "must",
        },
        {
          id: "co-m2",
          resumeSection: "Skills",
          resumeBullet: "Languages: Python, TypeScript, SQL, C++, Go",
          requirement: "Proficiency in Python and familiarity with Go or C++ for low-latency services.",
          priority: "must",
        },
      ],
      gaps: [
        {
          id: "co-g1",
          summary: "No evidence of Kubernetes",
          requirement: "Deploying and operating containerized workloads on Kubernetes.",
          priority: "must",
        },
        {
          id: "co-g2",
          summary: "No evidence of retrieval evaluation benchmarks",
          requirement: "Designing offline IR metrics such as NDCG or MRR for ranking iterations.",
          priority: "nice",
        },
      ],
    },
    {
      jobId: 4105,
      title: "Backend Engineer, Core Platform",
      companyName: "Ada",
      locationRaw: "Remote, Canada",
      workMode: "remote",
      postedAt: "2026-11-28T14:00:00Z",
      url: "https://boards.greenhouse.io/ada/jobs/4105",
      score: 71,
      level: {
        jobLevel: "mid",
        resumeLevel: "new_grad",
        hint: "Listed as Mid · above your New grad profile",
      },
      matchedPairs: [
        {
          id: "ada-m1",
          resumeSection: "Experience",
          resumeBullet:
            "Built Python and FastAPI ingestion endpoints for merchant payout reconciliation, cutting batch retry failures by 38% across PostgreSQL jobs.",
          requirement: "Production experience shipping Python web services and relational schemas.",
          priority: "must",
        },
        {
          id: "ada-m2",
          resumeSection: "Projects",
          resumeBullet:
            "Built a Redis-backed background job runner in Python with structured logging, dead-letter retries, and Docker Compose integration tests.",
          requirement: "Experience operating Redis queues and diagnosing background worker failures.",
          priority: "must",
        },
      ],
      gaps: [
        {
          id: "ada-g1",
          summary: "No evidence of Kubernetes",
          requirement: "Experience managing services in Kubernetes and Terraform on AWS.",
          priority: "must",
        },
        {
          id: "ada-g2",
          summary: "No evidence of 3+ years full-time ownership",
          requirement: "3+ years leading multi-quarter backend architecture projects.",
          priority: "must",
        },
      ],
    },
    {
      jobId: 5210,
      title: "Software Developer, Web Platform",
      companyName: "Clio",
      locationRaw: "Vancouver, BC",
      workMode: "onsite",
      postedAt: "2026-11-20T19:00:00Z",
      url: "https://boards.greenhouse.io/clio/jobs/5210",
      score: 65,
      level: {
        jobLevel: "new_grad",
        resumeLevel: "new_grad",
        hint: null,
      },
      matchedPairs: [
        {
          id: "cl-m1",
          resumeSection: "Experience",
          resumeBullet:
            "Shipped TypeScript and React account activity filters with cursor pagination and automated Vitest coverage for 180k monthly active users.",
          requirement: "Experience building accessible React + TypeScript web interfaces with unit tests.",
          priority: "must",
        },
      ],
      gaps: [
        {
          id: "cl-g1",
          summary: "No evidence of Ruby on Rails",
          requirement: "Working knowledge of Ruby on Rails MVC apps and ActiveRecord migrations.",
          priority: "must",
        },
        {
          id: "cl-g2",
          summary: "No evidence of design system packaging",
          requirement: "Maintaining shared component libraries across multiple product teams.",
          priority: "nice",
        },
      ],
    },
  ],
};
