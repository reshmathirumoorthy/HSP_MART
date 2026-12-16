"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import styles from "./portal-shell.module.css";

export type PortalNavItem = { href: string; label: string };

export function PortalNav({ items }: { items: readonly PortalNavItem[] }) {
  const pathname = usePathname();

  return (
    <nav className={styles.nav} aria-label="Partner sections">
      {items.map((item) => {
        const isRoot = item.href === "/partner" || item.href === "/franchise/dashboard";
        const active = isRoot
          ? pathname === item.href
          : pathname === item.href || pathname.startsWith(`${item.href}/`);
        return (
          <Link
            key={item.href}
            href={item.href}
            className={`${styles.navLink} ${active ? styles.navLinkActive : ""}`}
            aria-current={active ? "page" : undefined}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
