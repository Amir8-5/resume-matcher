import Link from "next/link";

import styles from "./site-shell.module.css";

export function SiteFooter() {
  return (
    <footer className={styles.footer}>
      <div className={styles.footerInner}>
        <p>Canadian job postings from public Greenhouse boards.</p>
        <nav aria-label="Footer" className={styles.footerLinks}>
          <Link href="/" className={styles.footerLink}>
            Home
          </Link>
          <Link href="/upload" className={styles.footerLink}>
            Upload
          </Link>
          <Link href="/jobs" className={styles.footerLink}>
            Jobs
          </Link>
        </nav>
      </div>
    </footer>
  );
}
