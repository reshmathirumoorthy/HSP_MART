import styles from "../partner-state.module.css";

export default function Loading() {
  return (
    <div data-testid="onboarding-loading" className={`${styles.state} ${styles.loading}`}>
      <p className="text-sm text-[var(--color-text-muted)]">Loading franchise onboarding…</p>
    </div>
  );
}
