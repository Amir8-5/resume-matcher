import { AlertCircle, ArrowLeft } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { getJob, type Job } from "@/lib/api/jobs";
import { parseId } from "@/lib/jobs-query";

import styles from "../jobs.module.css";
import { JobDetail } from "./job-detail";

// Uses the same cached getJob() call as the page, so this adds no API request.
export async function generateMetadata({ params }: PageProps<"/jobs/[id]">): Promise<Metadata> {
  const id = parseId((await params).id);
  const job = id === null ? null : await getJob(id).catch(() => null);
  return {
    title: job ? `${job.title} at ${job.company_name} · Resume matcher` : "Job · Resume matcher",
  };
}

export default function JobPage({ params }: PageProps<"/jobs/[id]">) {
  // The id is only known at request time, so the job streams in behind Suspense.
  return (
    <main id="main-content" className={styles.detailMain}>
      <p className={styles.back}>
        <Link href="/jobs" className={styles.backLink}>
          <ArrowLeft size={16} strokeWidth={1.75} aria-hidden="true" />
          All jobs
        </Link>
      </p>
      <Suspense
        fallback={
          <p role="status" className={styles.loadingState}>
            Loading job…
          </p>
        }
      >
        <JobContent params={params} />
      </Suspense>
    </main>
  );
}

async function JobContent({ params }: Pick<PageProps<"/jobs/[id]">, "params">) {
  // A malformed id would get a 422 from the API; treat it as not found.
  const id = parseId((await params).id);
  if (id === null) notFound();

  let job: Job | null;
  try {
    job = await getJob(id);
  } catch (error) {
    console.error(`job page: API request for job ${id} failed`, error);
    return (
      <div role="alert" className={styles.alert}>
        <AlertCircle size={18} strokeWidth={1.75} className={styles.alertIcon} aria-hidden="true" />
        <p>Couldn&apos;t load this job right now. Try again in a minute.</p>
      </div>
    );
  }
  // Unknown and non-Canadian ids look the same: the API returns 404 for both.
  if (!job) notFound();

  return <JobDetail job={job} />;
}
