import { PageHero } from "@/components/internal/EditorialPage";
import styles from "@/components/discovery/wishlist.module.css";

export default function WishlistLoading() {
  return (
    <div
      className={styles.page}
      data-nav-surface="dark"
      data-wishlist-surface="dark"
      aria-busy="true"
      aria-label="Loading wishlist"
    >
      <PageHero
        eyebrow="Wishlist"
        title="Your Wishlist"
        lead="Your favourite finds, all in one place."
        compact
      />
      <div className={`shell ${styles.container}`}>
        <div className={styles.skeletonGrid}>
          <div className={styles.skeletonCard} />
          <div className={styles.skeletonCard} />
          <div className={styles.skeletonCard} />
          <div className={styles.skeletonCard} />
        </div>
      </div>
    </div>
  );
}
