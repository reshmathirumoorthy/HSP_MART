"use client";

import styles from "../../partner-state.module.css";

export default function Error({ retry }: { error: Error & { digest?: string }; retry: () => void }) {
  return (
    <div data-testid="franchise-order-detail-error" className={styles.state}>
      <h1 className="font-serif text-2xl">Order details could not be loaded</h1>
      <p className="mt-2 text-sm text-[var(--color-text-secondary)]">Please try again. If the problem continues, contact HSP.</p>
      <button type="button" data-testid="franchise-order-detail-retry" onClick={retry}
        className={styles.retry}>
        Try again
      </button>
    </div>
  );
}
