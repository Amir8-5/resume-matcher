import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { listCompanies } from "@/lib/api/jobs";
import { getResumeMatches } from "@/lib/api/matches";

import styles from "../../resume-flow.module.css";
import { MatchesFlow } from "./matches-flow";

export const metadata: Metadata = {
  title: "Matches — Resume matcher",
  description: "Canadian job postings ranked against your uploaded resume.",
  robots: { index: false, follow: false },
};

async function ResumeMatchesLoader({
  params,
}: Pick<PageProps<"/resumes/[id]/matches">, "params">) {
  const { id } = await params;
  const [matchesResult, companies] = await Promise.all([
    getResumeMatches(id),
    listCompanies().catch(() => []),
  ]);

  if (!matchesResult.ok && matchesResult.status === 404) {
    notFound();
  }

  if (!matchesResult.ok && matchesResult.status === 409) {
    return (
      <MatchesFlow
        key={`${id}:not-ready`}
        resumeId={id}
        initialItems={[]}
        companies={companies}
        initialNotReady
      />
    );
  }

  return (
    <MatchesFlow
      key={id}
      resumeId={id}
      initialItems={matchesResult.ok ? matchesResult.data.items : []}
      companies={companies}
      level={matchesResult.ok ? matchesResult.data.level : null}
      initialError={matchesResult.ok ? null : matchesResult.error.message}
    />
  );
}

export default function ResumeMatchesPage({ params }: PageProps<"/resumes/[id]/matches">) {
  return (
    <main id="main-content" className={styles.page}>
      <Suspense
        fallback={
          <section className={styles.readingCard} aria-label="Loading matches">
            <p role="status" className={styles.loadingState}>
              Loading your matches…
            </p>
          </section>
        }
      >
        <ResumeMatchesLoader params={params} />
      </Suspense>
    </main>
  );
}
