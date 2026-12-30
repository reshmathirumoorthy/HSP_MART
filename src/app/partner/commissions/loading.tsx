import styles from "../partner-state.module.css";

export default function Loading() {
  return (
    <div data-testid="franchise-commissions-loading" className={`${styles.state} ${styles.loading}`}>
      <p className="text-sm text-[var(--color-text-muted)]">Loading commission ledger…</p>
    </div>
  );
}
