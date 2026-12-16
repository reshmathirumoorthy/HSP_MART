import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getCurrentUser } from "@/lib/auth/dal";
import { homeFor } from "@/lib/auth/token";
import { LoginForm } from "./LoginForm";
import { LanguageSwitch } from "@/components/LanguageSwitch";
import { getT } from "@/lib/i18n/server";
import { MESSAGES } from "@/lib/i18n/dict";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "./login.module.css";

export const metadata: Metadata = { title: "Sign in", robots: { index: false } };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  await loadSiteData();
  const { next } = await searchParams;
  const user = await getCurrentUser();
  if (user) redirect(homeFor(user.role));
  const { locale, t } = await getT();

  return (
    <main className={styles.page} lang={locale} data-nav-surface="dark">
      <div className={`shell ${styles.shell}`}>
        <section className={styles.intro}>
          <p className={styles.eyebrow}>HSP account</p>
          <h1 data-testid="login-title" className={styles.title}>{t("login.title")}</h1>
          <p className={styles.lead}>{t("login.subtitle")}</p>
          <div className={styles.introRule} />
          <ul className={styles.introMeta}>
            <li>Orders &amp; bulk requests</li>
            <li>Saved addresses &amp; wishlist</li>
            <li>Partner dashboards</li>
          </ul>
        </section>

        <section className={styles.formPanel} aria-label={t("login.title")}>
          <div className={styles.panelHead}>
            <p className={styles.panelEyebrow}>Secure sign in</p>
            <div className={styles.language}>
              <LanguageSwitch locale={locale} back={next ? `/login?next=${encodeURIComponent(next)}` : "/login"} />
            </div>
          </div>
          <LoginForm next={next} m={MESSAGES[locale]} />
        </section>
      </div>
    </main>
  );
}
