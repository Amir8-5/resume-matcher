"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import styles from "./preview.module.css";

const PREVIEW_ROUTES = [
  { href: "/preview/upload", label: "Upload" },
  { href: "/preview/review", label: "Review" },
  { href: "/preview/matches", label: "Matches" },
] as const;

export type PreviewBarProps = {
  current: "/preview/upload" | "/preview/review" | "/preview/matches";
  controls?: ReactNode;
};

export function PreviewBar({ current, controls }: PreviewBarProps) {
  return (
    <div className={styles.previewBar} role="region" aria-label="Preview controls">
      <div className={styles.previewMeta}>
        <span className={styles.previewBadge}>Preview · Sample data</span>
        <nav aria-label="Preview screens" className={styles.previewNav}>
          {PREVIEW_ROUTES.map((route) => {
            const active = route.href === current;
            return (
              <Link
                key={route.href}
                href={route.href}
                aria-current={active ? "page" : undefined}
                className={
                  active
                    ? `${styles.previewNavLink} ${styles.previewNavLinkActive}`
                    : styles.previewNavLink
                }
              >
                {route.label}
              </Link>
            );
          })}
        </nav>
      </div>
      {controls && <div className={styles.stateSwitch}>{controls}</div>}
    </div>
  );
}
