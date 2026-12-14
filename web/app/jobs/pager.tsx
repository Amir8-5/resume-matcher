import { ArrowLeft, ArrowRight } from "lucide-react";
import Link from "next/link";

import styles from "./jobs.module.css";

export type PagerProps = {
  /** The next page, or null on the last page. */
  nextHref: string | null;
  /** Page 1 of the same filters, or null when already on it. */
  firstHref: string | null;
};

// Cursor pagination only goes forward; the browser's Back button covers the rest.
export function Pager({ nextHref, firstHref }: PagerProps) {
  if (!nextHref && !firstHref) return null;
  return (
    <nav aria-label="Pagination" className={styles.pager}>
      {firstHref && (
        <Link href={firstHref} className={styles.pagerLink}>
          <ArrowLeft size={15} strokeWidth={1.75} aria-hidden="true" />
          Back to first page
        </Link>
      )}
      {nextHref && (
        <Link href={nextHref} className={`${styles.pagerLink} ${styles.next}`}>
          Next page
          <ArrowRight size={15} strokeWidth={1.75} aria-hidden="true" />
        </Link>
      )}
    </nav>
  );
}
