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
    <main className={styles.main}>
      <h1>Jobs in Canada</h1>
      <Suspense fallback={<p role="status">Loading jobs…</p>}>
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
    return <p role="alert">Couldn&apos;t load jobs right now. Try again in a minute.</p>;
  }

  const [companies, page] = result;
  const firstPage = withoutCursor(query);
  return (
    <>
      <JobFilters companies={companies} values={query} />
      {page.kind === "invalid-cursor" ? (
        <p role="alert">
          This page link is no longer valid.{" "}
          <Link href={jobsHref(firstPage)}>Go to the first page</Link>.
        </p>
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
