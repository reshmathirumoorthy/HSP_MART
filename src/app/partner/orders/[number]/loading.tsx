import styles from "../../partner-state.module.css";

export default function Loading() {
  return (
    <div data-testid="franchise-order-detail-loading" className={`${styles.state} ${styles.loading}`}>
      <p className="text-sm text-[var(--color-text-muted)]">Loading order details…</p>
    </div>
  );
}
