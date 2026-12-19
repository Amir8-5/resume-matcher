import { ArrowLeft } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { getResume } from "@/lib/api/resumes";

import styles from "../resume-flow.module.css";
import { ReviewFlow } from "./review-flow";

export const metadata: Metadata = {
  title: "Review resume — Resume matcher",
  description: "Review and edit your parsed resume bullets before matching against Canadian jobs.",
  robots: { index: false, follow: false },
};

async function ResumeReviewLoader({ params }: Pick<PageProps<"/resumes/[id]">, "params">) {
  const { id } = await params;
  const result = await getResume(id);
  if (!result.ok && result.status === 404) {
    notFound();
  }
  return (
    <ReviewFlow
      key={id}
      resumeId={id}
      initialResume={result.ok ? result.data : null}
      initialError={result.ok ? null : result.error.message}
    />
  );
}

export default function ResumeReviewPage({ params }: PageProps<"/resumes/[id]">) {
  return (
    <main id="main-content" className={styles.narrowPage}>
      <p className={styles.back}>
        <Link href="/upload" className={styles.backLink}>
          <ArrowLeft size={16} strokeWidth={1.75} aria-hidden="true" />
          Upload another resume
        </Link>
      </p>
      <Suspense
        fallback={
          <section className={styles.readingCard} aria-label="Loading resume">
            <p role="status" className={styles.loadingState}>
              Loading your resume…
            </p>
          </section>
        }
      >
        <ResumeReviewLoader params={params} />
      </Suspense>
    </main>
  );
}
