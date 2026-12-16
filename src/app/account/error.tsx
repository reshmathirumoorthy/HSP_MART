"use client";

import Link from "next/link";
import { PageHero } from "@/components/internal/EditorialPage";
import styles from "@/components/account/account.module.css";

export default function AccountError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div
      className={styles.page}
      data-nav-surface="dark"
      data-account-surface="dark"
    >
      <PageHero
        eyebrow="HSP account"
        title="Unable to load your account"
        lead="We could not reach your account details right now. Please try again in a moment."
        compact
      />
      <div className={`shell ${styles.shell}`}>
        <div className={styles.notFound} role="alert">
          <h2 className={styles.emptyTitle}>Temporary connection issue</h2>
          <p className={styles.emptyCopy}>
            Your saved details, orders, and quotes are safe. Retry loading this
            page or return to the storefront.
          </p>
          <div className={styles.actions}>
            <button type="button" className="btn btn--dark" onClick={() => reset()}>
              Try again
            </button>
            <Link href="/" className={styles.ghost}>
              Back to storefront
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
