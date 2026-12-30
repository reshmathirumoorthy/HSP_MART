"use client";

import { useEffect } from "react";
import styles from "./portal-state.module.css";

export default function Error({
  error,
  retry,
}: {
  error: unknown;
  retry: () => void;
}) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className={styles.state} data-testid="franchise-portal-error" role="alert">
      <p className={styles.eyebrow}>HSP Mart</p>
      <h1 className={styles.title}>Franchise dashboard could not be loaded</h1>
      <p className={styles.message}>Please try again. If the problem continues, contact HSP.</p>
      <button type="button" className={styles.retry} onClick={retry} data-testid="franchise-portal-retry">
        Try again
      </button>
    </div>
  );
}
