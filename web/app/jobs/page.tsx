import { AlertCircle } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { listCompanies, listJobs } from "@/lib/api/jobs";
import { hasFilters, jobsHref, parseJobsQuery, withoutCursor } from "@/lib/jobs-query";

import { JobFilters } from "./job-filters";
import { JobList } from "./job-list";
import styles from "./jobs.module.css";
import { Pager } from "./pager";

export const metadata: Metadata = {
  title: "Jobs in Canada · Resume matcher",
};

export default function JobsPage({ searchParams }: PageProps<"/jobs">) {
  // The heading and the fallback are the static shell; the results depend on the URL,
  // so they stream in at request time.
  return (
    <main id="main-content" className={styles.main}>
      <header className={styles.pageHeader}>
        <h1>Jobs in Canada</h1>
        <p className={styles.pageLead}>Open roles across seeded Canadian company boards.</p>
      </header>
      <Suspense
        fallback={
          <p role="status" className={styles.loadingState}>
            Loading jobs…
          </p>
        }
      >
        <JobsResults searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function JobsResults({ searchParams }: Pick<PageProps<"/jobs">, "searchParams">) {
  const query = parseJobsQuery(await searchParams);
  const result = await Promise.all([listCompanies(), listJobs(query)]).catch((error: unknown) => {
    console.error("jobs page: API request failed", error);
    return null;
  });
  if (!result) {
    return (
      <div role="alert" className={styles.alert}>
        <AlertCircle size={18} strokeWidth={1.75} className={styles.alertIcon} aria-hidden="true" />
        <p>Couldn&apos;t load jobs right now. Try again in a minute.</p>
      </div>
    );
  }

  const [companies, page] = result;
  const firstPage = withoutCursor(query);
  return (
    <>
      <JobFilters companies={companies} values={query} />
      {page.kind === "invalid-cursor" ? (
        <div role="alert" className={`${styles.alert} ${styles.alertWarning}`}>
          <AlertCircle size={18} strokeWidth={1.75} className={styles.alertIcon} aria-hidden="true" />
          <p>
            This page link is no longer valid.{" "}
            <Link href={jobsHref(firstPage)}>Go to the first page</Link>.
          </p>
        </div>
      ) : (
        <>
          <JobList jobs={page.items} filtered={hasFilters(query)} />
          <Pager
            nextHref={page.nextCursor ? jobsHref({ ...firstPage, cursor: page.nextCursor }) : null}
            firstHref={query.cursor ? jobsHref(firstPage) : null}
          />
        </>
      )}
    </>
  );
}
