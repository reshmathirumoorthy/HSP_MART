"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Briefcase,
  ClipboardCheck,
  FileText,
  LayoutDashboard,
  MapPin,
  MessageSquareWarning,
  Package,
  Sparkles,
  Users,
  Wallet,
} from "lucide-react";
import styles from "./franchise-portal.module.css";

export type FranchiseNavItem = { href: string; label: string };

function NavIcon({ href }: { href: string }) {
  const props = { size: 16, strokeWidth: 1.65, className: styles.navIcon, "aria-hidden": true as const };
  if (href === "/franchise/dashboard") return <LayoutDashboard {...props} />;
  if (href.includes("onboarding")) return <ClipboardCheck {...props} />;
  if (href.includes("operations")) return <Briefcase {...props} />;
  if (href.includes("leads")) return <Users {...props} />;
  if (href.includes("orders")) return <Package {...props} />;
  if (href.includes("commissions")) return <Wallet {...props} />;
  if (href.includes("complaints")) return <MessageSquareWarning {...props} />;
  if (href.includes("quotes")) return <FileText {...props} />;
  if (href.includes("territories")) return <MapPin {...props} />;
  if (href.includes("coach")) return <Sparkles {...props} />;
  return <LayoutDashboard {...props} />;
}

export function FranchiseNav({
  items,
  variant,
}: {
  items: readonly FranchiseNavItem[];
  variant: "sidebar" | "mobile";
}) {
  const pathname = usePathname();
  const listClass = variant === "sidebar" ? styles.sidebarNav : styles.mobileNav;

  return (
    <ul className={listClass}>
      {items.map((item) => {
        const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
        return (
          <li key={item.href}>
            <Link
              href={item.href}
              className={`${styles.link} ${active ? styles.active : ""}`}
              aria-current={active ? "page" : undefined}
            >
              <NavIcon href={item.href} />
              <span>{item.label}</span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
