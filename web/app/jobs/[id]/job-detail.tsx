import { AlertCircle, ArrowUpRight } from "lucide-react";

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
    <article className={styles.detailArticle}>
      <header className={styles.detailHeader}>
        <h1 className={styles.detailTitle}>
          {job.title}
          {closed && (
            <>
              {" "}
              <span className={styles.badge}>Closed</span>
            </>
          )}
        </h1>
        <div className={styles.detailMetaGroup}>
          <p className={styles.detailMeta}>{meta}</p>
          {posted && <p className={styles.detailPosted}>Posted {posted}</p>}
        </div>
      </header>

      {job.snippet && (
        <section className={styles.snippetCard} aria-label="Job summary">
          <h2 className={styles.snippetLabel}>About the role</h2>
          <p className={styles.snippet}>{job.snippet}</p>
        </section>
      )}

      {closed && (
        <div className={styles.closedNotice}>
          <AlertCircle size={18} strokeWidth={1.75} className={styles.alertIcon} aria-hidden="true" />
          <p>This posting is closed; the original page may no longer be available.</p>
        </div>
      )}

      {isWebUrl(job.url) && (
        <p className={styles.ctaWrap}>
          <a
            href={job.url}
            target="_blank"
            rel="noopener noreferrer"
            className={styles.externalCta}
          >
            View the full posting<span className={styles.srOnly}> (opens in a new tab)</span>
            <ArrowUpRight size={17} strokeWidth={1.75} aria-hidden="true" />
          </a>
        </p>
      )}
    </article>
  );
}
