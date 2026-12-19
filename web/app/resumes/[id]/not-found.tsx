import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import styles from "../resume-flow.module.css";

export default function ResumeNotFound() {
  return (
    <main id="main-content" className={styles.narrowPage}>
      <p className={styles.back}>
        <Link href="/upload" className={styles.backLink}>
          <ArrowLeft size={16} strokeWidth={1.75} aria-hidden="true" />
          Upload a resume
        </Link>
      </p>
      <div className={styles.notFoundCard}>
        <h1>Resume not found</h1>
        <p>
          This resume doesn&apos;t exist or expired after one hour. Upload your file again to review
          your bullets and find matches.
        </p>
        <Link href="/upload" className={styles.primaryButton}>
          Upload your resume
        </Link>
      </div>
    </main>
  );
}
