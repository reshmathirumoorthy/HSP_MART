"use client";

import Link from "next/link";
import { PageHero } from "@/components/internal/EditorialPage";
import styles from "@/components/discovery/wishlist.module.css";

export default function WishlistError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div
      className={styles.page}
      data-nav-surface="dark"
      data-wishlist-surface="dark"
    >
      <PageHero
        eyebrow="Wishlist"
        title="Unable to load your wishlist"
        lead="Something went wrong while loading your saved items."
        compact
      />
      <div className={`shell ${styles.container}`}>
        <section className={styles.emptyWrap} role="alert">
          <div className={styles.emptyInner}>
            <h2 className={styles.emptyTitle}>Please try again</h2>
            <p className={styles.emptyCopy}>
              Your saved products are still preserved. Retry loading the page or
              continue browsing our collection.
            </p>
            <div className={styles.emptyActions}>
              <button
                type="button"
                className="btn btn--dark"
                onClick={() => reset()}
              >
                Try again
              </button>
              <Link href="/products" className={styles.continueLink}>
                Browse products
              </Link>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
