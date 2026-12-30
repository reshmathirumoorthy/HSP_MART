"use client";

import styles from "../partner-state.module.css";

export default function Error({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div data-testid="onboarding-error" className={styles.state}>
      <h1 className="font-serif text-2xl">Franchise onboarding could not be loaded</h1>
      <p className="mt-2 text-sm text-[var(--color-text-secondary)]">
        Please try again. If the problem continues, contact HSP.
      </p>
      <button type="button" data-testid="onboarding-retry" onClick={reset}
        className={styles.retry}>
        Try again
      </button>
    </div>
  );
}
