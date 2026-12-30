import type { ReactNode } from "react";
import { logoutAction } from "@/app/login/actions";
import type { CurrentUser } from "@/lib/auth/dal";
import { LanguageSwitch } from "@/components/LanguageSwitch";
import { PageHero } from "@/components/internal/EditorialPage";
import { PortalNav, type PortalNavItem } from "./PortalNav";
import styles from "./portal-shell.module.css";

export type { PortalNavItem };

export function PortalShell({
  title,
  user,
  nav,
  children,
}: {
  title: string;
  user: CurrentUser;
  nav: PortalNavItem[];
  children: ReactNode;
}) {
  return (
    <div className={styles.root} data-nav-surface="dark" data-portal-surface="dark">
      <PageHero
        eyebrow="HSP Mart · Partner Portal"
        title={title}
        compact
        meta={
          <span data-testid="portal-user" className={styles.user}>
            {user.name ?? user.email ?? user.phone} ·{" "}
            <span data-testid="portal-role" className={styles.rolePill}>
              {user.role.replaceAll("_", " ")}
            </span>
          </span>
        }
        actions={
          <div className={styles.actions}>
            <LanguageSwitch locale={user.locale} back={nav[0]?.href ?? "/"} />
            <form action={logoutAction}>
              <button type="submit" className={styles.signOut}>
                Sign out
              </button>
            </form>
          </div>
        }
      />
      <div className={styles.body}>
        {nav.length > 0 && <PortalNav items={nav} />}
        <div className={styles.content}>{children}</div>
      </div>
    </div>
  );
}

export function Stat({
  label,
  value,
  hint,
  testId,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  testId?: string;
}) {
  return (
    <div className={styles.stat}>
      <p className={styles.statLabel}>{label}</p>
      <p data-testid={testId} className={styles.statValue}>
        {value}
      </p>
      {hint ? <p className={styles.statHint}>{hint}</p> : null}
    </div>
  );
}
