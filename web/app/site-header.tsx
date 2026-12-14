import Link from "next/link";
import { Suspense } from "react";

import { SiteNav, SiteNavLinks } from "./site-nav";
import styles from "./site-shell.module.css";

export function SiteHeader() {
  return (
    <header className={styles.header}>
      <div className={styles.headerInner}>
        <Link href="/" className={styles.brand}>
          <span className={styles.brandMark} aria-hidden="true" />
          <span>Resume matcher</span>
        </Link>
        <Suspense fallback={<SiteNavLinks />}>
          <SiteNav />
        </Suspense>
      </div>
    </header>
  );
}
