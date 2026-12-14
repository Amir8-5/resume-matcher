import { ChevronRight } from "lucide-react";
import Link from "next/link";

import type { JobListItem } from "@/lib/api/jobs";
import { formatPostedDate } from "@/lib/format";

import styles from "./jobs.module.css";

export type JobListProps = {
  jobs: JobListItem[];
  filtered: boolean;
};

export function JobList({ jobs, filtered }: JobListProps) {
  if (jobs.length === 0) {
    return (
      <p className={styles.emptyState}>
        {filtered ? "No jobs match these filters." : "No jobs found."}
      </p>
    );
  }
  return (
    <ul className={styles.list}>
      {jobs.map((job) => (
        <JobRow key={job.id} job={job} />
      ))}
    </ul>
  );
}

export function JobRow({ job }: { job: JobListItem }) {
  const meta = [job.company_name, job.location_raw, formatPostedDate(job.posted_at)]
    .filter(Boolean)
    .join(" · ");
  return (
    <li className={styles.row}>
      <div className={styles.rowBody}>
        <Link href={`/jobs/${job.id}`} className={styles.title}>
          {job.title}
        </Link>
        <p className={styles.meta}>{meta}</p>
      </div>
      <ChevronRight size={18} strokeWidth={1.75} className={styles.rowChevron} aria-hidden="true" />
    </li>
  );
}
