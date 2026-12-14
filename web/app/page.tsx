import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";
import { HealthStatus } from "./health-status";
import styles from "./page.module.css";

async function ApiStatus() {
  // Server-side base URL of the FastAPI service (http://api:8000 inside Compose).
  const apiUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";
  let ok = false;
  try {
    const res = await fetch(`${apiUrl}/api/v1/healthz`, {
      signal: AbortSignal.timeout(2000),
    });
    ok = res.ok;
  } catch {
    ok = false;
  }
  return <HealthStatus ok={ok} />;
}

export default function Home() {
  return (
    <main id="main-content" className={styles.main}>
      <section className={styles.hero}>
        <h1 className={styles.title}>Match your resume to Canadian job postings.</h1>
        <p className={styles.lead}>
          Upload a resume to see ranked roles across Canadian company boards, with the bullets that
          fit each requirement and the gaps left uncovered.
        </p>
        <div className={styles.actions}>
          <Link href="/jobs" className={styles.primaryCta}>
            Browse jobs
            <ArrowRight size={17} strokeWidth={1.75} aria-hidden="true" />
          </Link>
          <p className={styles.comingSoon}>Resume upload and matching are coming soon.</p>
        </div>
      </section>

      <section className={styles.pillars} aria-label="How it works">
        <div className={styles.pillar}>
          <span className={styles.pillarIndex} aria-hidden="true">
            01
          </span>
          <h2 className={styles.pillarTitle}>Direct company boards</h2>
          <p className={styles.pillarBody}>
            Canadian openings pulled directly from public Greenhouse boards, each linking back to
            the original posting.
          </p>
        </div>
        <div className={styles.pillar}>
          <span className={styles.pillarIndex} aria-hidden="true">
            02
          </span>
          <h2 className={styles.pillarTitle}>Bullet-level evidence</h2>
          <p className={styles.pillarBody}>
            Every match pairs specific bullets from your resume with the requirements they address,
            so rankings stay transparent.
          </p>
        </div>
        <div className={styles.pillar}>
          <span className={styles.pillarIndex} aria-hidden="true">
            03
          </span>
          <h2 className={styles.pillarTitle}>Clear requirement gaps</h2>
          <p className={styles.pillarBody}>
            See what a posting asks for that your resume doesn&apos;t cover yet before you decide
            where to apply.
          </p>
        </div>
      </section>

      <div className={styles.statusBar}>
        <Suspense
          fallback={
            <p role="status" className={styles.status}>
              <span className={`${styles.statusDot} ${styles.statusDotPending}`} aria-hidden="true" />
              API: checking…
            </p>
          }
        >
          <ApiStatus />
        </Suspense>
      </div>
    </main>
  );
}
