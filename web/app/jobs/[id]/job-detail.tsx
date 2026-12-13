import type { Job } from "@/lib/api/jobs";
import { formatPostedDate } from "@/lib/format";

import styles from "../jobs.module.css";

// Postings come from Greenhouse; only link out to ordinary web URLs.
function isWebUrl(url: string): boolean {
  return /^https?:\/\//i.test(url);
}

export function JobDetail({ job }: { job: Job }) {
  const closed = job.status === "closed";
  const meta = [job.company_name, job.location_raw].filter(Boolean).join(" · ");
  const posted = formatPostedDate(job.posted_at);
  return (
    <article>
      <h1>
        {job.title}
        {closed && (
          <>
            {" "}
            <span className={styles.badge}>Closed</span>
          </>
        )}
      </h1>
      <p className={styles.meta}>{meta}</p>
      {posted && <p className={styles.meta}>Posted {posted}</p>}
      {job.snippet && <p className={styles.snippet}>{job.snippet}</p>}
      {closed && (
        <p className={styles.note}>
          This posting is closed; the original page may no longer be available.
        </p>
      )}
      {isWebUrl(job.url) && (
        <p>
          <a href={job.url} target="_blank" rel="noopener noreferrer">
            View the full posting<span className={styles.srOnly}> (opens in a new tab)</span> →
          </a>
        </p>
      )}
    </article>
  );
}
