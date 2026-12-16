"use client";

import styles from "../partner-state.module.css";

export default function Error({ retry }: { error: Error & { digest?: string }; retry: () => void }) {
  return (
    <div data-testid="operations-error" className={styles.state}>
      <h1 className="font-serif text-2xl">Business summary could not be loaded</h1>
      <p className="mt-2 text-sm text-[var(--color-text-secondary)]">Please try again. If the problem continues, contact HSP.</p>
      <button type="button" data-testid="operations-retry" onClick={retry}
        className={styles.retry}>
        Try again
      </button>
    </div>
  );
}
