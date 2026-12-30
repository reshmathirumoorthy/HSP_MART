import styles from "./portal-state.module.css";

export default function Loading() {
  return (
    <div className={styles.state} data-testid="franchise-portal-loading" role="status" aria-live="polite">
      <p className={styles.eyebrow}>HSP Mart</p>
      <h1 className={styles.title}>Loading franchise dashboard…</h1>
      <div className={styles.skeletonGrid} aria-hidden="true">
        <div className={styles.skeletonCard}>
          <span className={styles.skeletonLineShort} />
          <span className={styles.skeletonLine} />
        </div>
        <div className={styles.skeletonCard}>
          <span className={styles.skeletonLineShort} />
          <span className={styles.skeletonLine} />
        </div>
        <div className={styles.skeletonCard}>
          <span className={styles.skeletonLineShort} />
          <span className={styles.skeletonLine} />
        </div>
      </div>
    </div>
  );
}
