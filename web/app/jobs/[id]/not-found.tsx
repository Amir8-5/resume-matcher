import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import styles from "../jobs.module.css";

export default function JobNotFound() {
  return (
    <main id="main-content" className={styles.detailMain}>
      <p className={styles.back}>
        <Link href="/jobs" className={styles.backLink}>
          <ArrowLeft size={16} strokeWidth={1.75} aria-hidden="true" />
          All jobs
        </Link>
      </p>
      <div className={styles.notFoundCard}>
        <h1>Job not found</h1>
        <p>This posting doesn&apos;t exist or isn&apos;t listed in Canada.</p>
        <Link href="/jobs" className={styles.externalCta}>
          Browse open jobs
        </Link>
      </div>
    </main>
  );
}
