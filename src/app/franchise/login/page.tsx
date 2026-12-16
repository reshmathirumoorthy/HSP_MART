import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getCurrentUser } from "@/lib/auth/dal";
import { homeFor, safeFranchisePath } from "@/lib/auth/token";
import { LanguageSwitch } from "@/components/LanguageSwitch";
import { getT } from "@/lib/i18n/server";
import { MESSAGES } from "@/lib/i18n/dict";
import { loadSiteData } from "@/lib/siteData.server";
import { FranchiseLoginForm } from "./FranchiseLoginForm";
import styles from "./franchise-login.module.css";

export const metadata: Metadata = { title: "Franchise portal sign in", robots: { index: false } };

export default async function FranchiseLoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  await loadSiteData();
  const { next: rawNext } = await searchParams;
  const next = safeFranchisePath(rawNext) ?? undefined;

  const user = await getCurrentUser();
  if (user) redirect(homeFor(user.role));

  const { locale, t } = await getT();
  const back = next ? `/franchise/login?next=${encodeURIComponent(next)}` : "/franchise/login";

  return (
    <main className={styles.page} lang={locale}>
      <div className={styles.shell}>
        <section className={styles.brand} aria-labelledby="franchise-login-title">
          <p className={styles.eyebrow}>{t("franchise.login.eyebrow")}</p>
          <h1 id="franchise-login-title" data-testid="franchise-login-title" className={styles.title}>
            {t("franchise.login.title")}
          </h1>
          <p className={styles.subtitle}>{t("franchise.login.subtitle")}</p>
          <div className={styles.brandRule} aria-hidden="true" />
          <p className={styles.brandNote}>{t("franchise.login.trust")}</p>
        </section>

        <section className={styles.formPanel} aria-label={t("franchise.portal")}>
          <div className={styles.panelHeader}>
            <LanguageSwitch locale={locale} back={back} />
            <span className={styles.badge}>{t("franchise.login.badge")}</span>
          </div>
          <FranchiseLoginForm next={next} m={MESSAGES[locale]} />
          <p className={styles.help}>{t("franchise.login.help")}</p>
        </section>
      </div>
    </main>
  );
}
