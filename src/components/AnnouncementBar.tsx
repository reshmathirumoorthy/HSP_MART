import Link from "next/link";
import styles from "./AnnouncementBar.module.css";

export function AnnouncementBar() {
  return (
    <div className={styles.bar} role="region" aria-label="Store notices">
      <div className={`shell ${styles.inner}`}>
        <p className={styles.message}>
          <span className={styles.item}>THE ART OF BESPOKE GIFTING</span>
          <span className={styles.sep} aria-hidden="true">•</span>
          <span className={styles.item}>WORLDWIDE WHITE-GLOVE DELIVERY</span>
          <span className={styles.sep} aria-hidden="true">•</span>
          <span className={styles.item}>PRIVATE COMMISSIONS</span>
        </p>
        <div className={styles.links}>
          <Link href="/account/orders" className={styles.link}>Track Order</Link>
          <span className={styles.sep} aria-hidden="true">|</span>
          <Link href="/contact" className={styles.link}>Need Help</Link>
        </div>
      </div>
    </div>
  );
}
