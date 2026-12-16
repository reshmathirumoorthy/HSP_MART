import Image from "next/image";
import Link from "next/link";
import { Leaf, Gift, Truck, Heart } from "lucide-react";
import styles from "./HomeHero.module.css";

const HERO_IMAGE = "/images/hero-luxury-hamper.jpg";

const benefits = [
  { num: "01", icon: Leaf, title: "Selected Treasures" },
  { num: "02", icon: Gift, title: "Bespoke Packaging" },
  { num: "03", icon: Truck, title: "White-Glove Delivery" },
  { num: "04", icon: Heart, title: "Crafted with Care" },
];

export function HomeHero() {
  return (
    <section className={styles.hero} aria-labelledby="home-hero-heading">
      <div className={styles.media} aria-hidden="true">
        <Image
          src={HERO_IMAGE}
          alt=""
          fill
          priority
          quality={95}
          sizes="100vw"
          className={styles.image}
        />
        <div className={styles.overlay} />
        <div className={styles.overlayBottom} />
      </div>

      <div className={styles.inner}>
        <div className={styles.copy}>
          <p className={styles.kicker}>
            <span>The HSP Signature Collection</span>
            <span className={styles.kickerDot} aria-hidden="true">•</span>
            <span>The Art of Gifting</span>
          </p>

          <h1 id="home-hero-heading" className={styles.title}>
            <span className={styles.titleLine}>Make Every Gift</span>
            <span className={styles.titleAccentRow}>
              <span className={styles.titleAccent}>Unforgettable.</span>
              <span className={styles.heart} aria-hidden="true">
                <svg viewBox="0 0 28 26" width="32" height="30" fill="none" xmlns="http://www.w3.org/2000/svg">
                  <path
                    d="M14 23.8C13.65 23.8 13.3 23.66 13.02 23.42C10.58 21.2 8.68 19.36 7.32 17.92C4.16 14.56 2.6 11.7 2.6 9.05C2.6 5.58 5.3 2.75 8.65 2.75C10.54 2.75 12.38 3.62 13.6 5.02L14 5.48L14.4 5.02C15.62 3.62 17.46 2.75 19.35 2.75C22.7 2.75 25.4 5.58 25.4 9.05C25.4 11.7 23.84 14.56 20.68 17.92C19.32 19.36 17.42 21.2 14.98 23.42C14.7 23.66 14.35 23.8 14 23.8Z"
                    stroke="currentColor"
                    strokeWidth="1.25"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </span>
            </span>
          </h1>

          <div className={styles.flourish} aria-hidden="true">
            <span className={styles.flourishLine} />
            <svg viewBox="0 0 40 20" width="34" height="17" fill="none" xmlns="http://www.w3.org/2000/svg">
              <path
                d="M2 12.5C7 12.5 10.5 11.5 14 9.5M38 12.5C33 12.5 29.5 11.5 26 9.5M20 15.5C18.2 13.6 14.5 10.5 14.5 7.2C14.5 5.1 16.1 3.6 18 3.6C19.1 3.6 19.7 4.2 20 4.9C20.3 4.2 20.9 3.6 22 3.6C23.9 3.6 25.5 5.1 25.5 7.2C25.5 10.5 21.8 13.6 20 15.5Z"
                stroke="currentColor"
                strokeWidth="1.1"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span className={styles.flourishLine} />
          </div>

          <p className={styles.lead}>
            Thoughtfully curated hampers and bespoke corporate gifts, crafted to make every occasion extraordinary.
          </p>

          <div className={styles.actions}>
            <Link href="/products" className={styles.cta}>
              <span>Explore Collections</span>
              <Gift className={styles.ctaIcon} strokeWidth={1.5} aria-hidden="true" />
            </Link>
          </div>
        </div>

        <div className={styles.benefitsWrap}>
          <div className={styles.benefits} aria-label="Service highlights">
            {benefits.map(({ num, icon: Icon, title }) => (
              <div key={title} className={styles.benefit}>
                <span className={styles.benefitIcon} aria-hidden="true">
                  <Icon strokeWidth={1.25} />
                </span>
                <div className={styles.benefitCopy}>
                  <span className={styles.benefitNum} data-num>{num} /</span>
                  <p className={styles.benefitTitle}>{title}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
