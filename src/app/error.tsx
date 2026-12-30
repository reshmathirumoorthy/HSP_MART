"use client";

import Link from "next/link";
import { PageHero } from "@/components/internal/EditorialPage";
import styles from "./not-found.module.css";

type Props = {
  error: Error & { digest?: string };
  reset: () => void;
};

/**
 * Route-level error boundary: gives users a recovery path instead of Next's
 * default blank page when a render throws.
 */
export default function Error({ error, reset }: Props) {
  return (
    <div className={styles.page} data-nav-surface="light">
      <PageHero
        eyebrow="Something went wrong"
        title="We hit an unexpected error"
        lead="The page could not be loaded. Try again, or head back to the homepage."
        meta={error?.digest ? <small>Reference: {error.digest}</small> : undefined}
        actions={
          <div className={styles.actions}>
            <button type="button" className="btn btn--dark" onClick={reset}>
              Try again
            </button>
            <Link href="/" className="btn btn--ghost-dark">
              Back to home
            </Link>
          </div>
        }
      />
    </div>
  );
}
