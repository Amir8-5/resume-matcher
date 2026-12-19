"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import styles from "./site-shell.module.css";

const NAV_ITEMS = [
  { href: "/", label: "Home" },
  { href: "/upload", label: "Upload" },
  { href: "/jobs", label: "Jobs" },
] as const;

function isActive(pathname: string | null, href: string): boolean {
  if (!pathname) return false;
  if (href === "/") return pathname === "/";
  if (href === "/upload") {
    return (
      pathname === "/upload" ||
      pathname.startsWith("/upload/") ||
      pathname === "/resumes" ||
      pathname.startsWith("/resumes/")
    );
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function SiteNav() {
  const pathname = usePathname();
  return <SiteNavLinks pathname={pathname} />;
}

export function SiteNavLinks({ pathname = null }: { pathname?: string | null }) {
  return (
    <nav aria-label="Primary" className={styles.nav}>
      {NAV_ITEMS.map((item) => {
        const active = isActive(pathname, item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={active ? `${styles.navLink} ${styles.navLinkActive}` : styles.navLink}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
