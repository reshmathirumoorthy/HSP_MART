import styles from "@/components/account/account.module.css";

export default function AccountLoading() {
  return (
    <div
      className={styles.page}
      data-nav-surface="dark"
      data-account-surface="dark"
      aria-busy="true"
      aria-label="Loading account"
    >
      <div className={styles.skeletonWrap}>
        <div className={styles.skeletonBar} />
        <div className={styles.skeletonGrid}>
          <div className={styles.skeletonCard} />
          <div className={styles.skeletonCard} />
          <div className={styles.skeletonCard} />
          <div className={styles.skeletonCard} />
        </div>
        <div className={styles.skeletonCard} />
      </div>
    </div>
  );
}
