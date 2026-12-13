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
    <main className={styles.main}>
      <h1>Resume matcher</h1>
      <p>Upload a resume, get ranked Canadian job postings. Coming soon.</p>
      <p>
        <Link href="/jobs">Browse jobs</Link>
      </p>
      <Suspense fallback={<p role="status">API: checking…</p>}>
        <ApiStatus />
      </Suspense>
    </main>
  );
}
