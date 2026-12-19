import styles from "./page.module.css";

export type HealthStatusProps = {
  ok: boolean;
};

export function HealthStatus({ ok }: HealthStatusProps) {
  return (
    <p role="status" data-ok={ok} className={styles.status}>
      <span
        className={ok ? `${styles.statusDot} ${styles.statusDotOk}` : `${styles.statusDot} ${styles.statusDotDown}`}
        aria-hidden="true"
      />
      API: {ok ? "ok" : "unreachable"}
    </p>
  );
}
