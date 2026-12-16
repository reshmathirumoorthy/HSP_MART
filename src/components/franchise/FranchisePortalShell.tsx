import Link from "next/link";
import type { ReactNode } from "react";
import { logoutAction } from "@/app/login/actions";
import { LanguageSwitch } from "@/components/LanguageSwitch";
import type { CurrentUser } from "@/lib/auth/dal";
import type { MessageKey } from "@/lib/i18n/dict";
import { getT } from "@/lib/i18n/server";
import { FranchiseNav, type FranchiseNavItem } from "./FranchiseNav";
import styles from "./franchise-portal.module.css";

const CORE_NAV: readonly { href: string; key: MessageKey }[] = [
  { href: "/franchise/dashboard", key: "franchise.nav.dashboard" },
  { href: "/franchise/onboarding", key: "franchise.nav.onboarding" },
];

const OPS_NAV: readonly { href: string; key: MessageKey }[] = [
  { href: "/partner/operations", key: "partner.nav.operations" },
  { href: "/partner/leads", key: "partner.nav.leads" },
  { href: "/partner/orders", key: "partner.nav.orders" },
  { href: "/partner/commissions", key: "partner.nav.commissions" },
  { href: "/partner/complaints", key: "partner.nav.complaints" },
  { href: "/partner/quotes", key: "partner.nav.quotes" },
  { href: "/partner/territories", key: "partner.nav.territories" },
  { href: "/partner/coach", key: "partner.nav.coach" },
];

export async function FranchisePortalShell({
  user,
  children,
}: {
  user: CurrentUser;
  children: ReactNode;
}) {
  const { locale, t } = await getT();
  const coreNav: FranchiseNavItem[] = CORE_NAV.map((item) => ({ href: item.href, label: t(item.key) }));
  const opsNav: FranchiseNavItem[] = OPS_NAV.map((item) => ({ href: item.href, label: t(item.key) }));
  const mobileNav: FranchiseNavItem[] = [...coreNav, ...opsNav];
  const accountName =
    user.name?.trim() || user.email?.trim() || user.phone?.trim() || t("franchise.account.member");

  return (
    <div className={styles.portal} data-portal-surface="dark" data-nav-surface="dark">
      <aside className={styles.sidebar}>
        <Link href="/franchise/dashboard" className={styles.brand} aria-label={t("franchise.portal")}>
          <span className={styles.brandMark} aria-hidden="true">H</span>
          <span className={styles.brandCopy}>
            <span className={styles.brandEyebrow}>HSP Mart</span>
            <span className={styles.brandName}>{t("franchise.portal")}</span>
          </span>
        </Link>

        <div className={styles.sidebarScroll}>
          <div className={styles.sidebarBlock}>
            <p className={styles.sidebarHeading}>{t("franchise.nav.heading")}</p>
            <FranchiseNav items={coreNav} variant="sidebar" />
          </div>

          <div className={styles.sidebarBlock}>
            <p className={styles.sidebarHeading}>Operations</p>
            <FranchiseNav items={opsNav} variant="sidebar" />
          </div>
        </div>

        <div className={styles.sidebarNote}>
          <p className={styles.sidebarNoteTitle}>{t("franchise.shell.secure")}</p>
          <p className={styles.sidebarNoteText}>{t("franchise.shell.readOnly")}</p>
        </div>
      </aside>

      <div className={styles.main}>
        <header className={styles.topbar}>
          <Link href="/franchise/dashboard" className={styles.mobileBrand}>
            <span className={styles.brandMarkSmall} aria-hidden="true">H</span>
            <span>{t("franchise.portal")}</span>
          </Link>

          <div className={styles.topbarRight}>
            <div className={styles.langWrap}>
              <LanguageSwitch locale={locale} back="/franchise/dashboard" />
            </div>
            <div className={styles.account} data-testid="franchise-account">
              <span className={styles.accountName}>{accountName}</span>
              <span className={styles.accountRole}>{t("franchise.account.role")}</span>
            </div>
            <form action={logoutAction}>
              <button type="submit" className={styles.signOut} data-testid="franchise-logout">
                {t("common.signOut")}
              </button>
            </form>
          </div>
        </header>

        <div className={styles.mobileNavBar}>
          <FranchiseNav items={mobileNav} variant="mobile" />
        </div>

        <main className={styles.content}>{children}</main>
      </div>
    </div>
  );
}
