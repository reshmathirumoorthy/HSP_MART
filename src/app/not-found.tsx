import Link from "next/link";
import { PageHero } from "@/components/internal/EditorialPage";
import styles from "./not-found.module.css";

export default function NotFound() {
  return (
    <div className={styles.page} data-nav-surface="light">
      <PageHero
        eyebrow="HSP Mart"
        title="Page not found"
        lead="The page you're looking for may have moved or is no longer available."
      />
      <div className={styles.inner}>
        <div className={styles.panel}>
          <div className={styles.actions}>
            <Link href="/" className="btn btn--dark">
              Back to home
            </Link>
            <Link href="/products" className="btn btn--ghost-dark">
              Shop products
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
