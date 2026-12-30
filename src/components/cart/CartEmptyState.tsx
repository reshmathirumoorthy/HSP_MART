import Image from "next/image";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { categories as categoryData } from "@/data/categories";
import styles from "./CartEmptyState.module.css";

type Props = {
  onShop?: () => void;
};

const EMPTY_CATEGORY_LABELS = [
  "Gifting",
  "Stationery",
  "Office Essentials",
  "Desk & Accessories",
  "Writing Instruments",
  "Presentation",
] as const;

const CARD_COPY: Record<(typeof EMPTY_CATEGORY_LABELS)[number], string> = {
  Gifting: "Curated hampers & corporate gifts",
  Stationery: "Notebooks, pads & fine paper",
  "Office Essentials": "Distinguished desk supplies",
  "Desk & Accessories": "Organisers & workspace accents",
  "Writing Instruments": "Signature pens & writing sets",
  Presentation: "Boards, folders & meeting tools",
};

const CARD_IMAGES: Record<(typeof EMPTY_CATEGORY_LABELS)[number], string> = {
  Gifting: "/images/categories/category-gifts.jpg",
  Stationery: "/images/categories/category-stationery-supplies.jpg",
  "Office Essentials": "/images/categories/category-office.jpg",
  "Desk & Accessories": "/images/categories/category-desk.jpg",
  "Writing Instruments": "/images/categories/category-writing.jpg",
  Presentation: "/images/categories/category-presentation.jpg",
};

export function CartEmptyState({ onShop }: Props) {
  const slugByLabel = new Map(
    categoryData.map((category) => [category.name, category.slug]),
  );

  const categories = EMPTY_CATEGORY_LABELS.map((label) => {
    const slug = slugByLabel.get(label);
    return {
      label,
      slug,
      blurb: CARD_COPY[label],
      image: CARD_IMAGES[label],
    };
  }).filter((category) => category.slug);

  return (
    <div className={styles.wrap}>
      <div className={styles.hero}>
        <span className={styles.iconRing} aria-hidden="true">
          <svg
            viewBox="0 0 24 24"
            width="28"
            height="28"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M6 7h12l1.5 12.2a1.6 1.6 0 0 1-1.6 1.8H6.1a1.6 1.6 0 0 1-1.6-1.8L6 7Z" />
            <path d="M9 10.5V6.5a3 3 0 0 1 6 0v4" />
          </svg>
        </span>
        <p className={styles.eyebrow}>Curated Selection</p>
        <h2 className={styles.title}>Your cart is currently empty.</h2>
        <p className={styles.copy}>
          Explore bespoke corporate hampers, executive stationery, and office essentials crafted for lasting impressions.
        </p>
        <div className={styles.ctaRow}>
          <Link href="/products" className={styles.cta} onClick={onShop}>
            Explore Catalogue
            <ArrowRight size={15} aria-hidden />
          </Link>
          <Link href="/bulk-quote" className={styles.ctaSecondary} onClick={onShop}>
            Request Bulk Quote
          </Link>
        </div>
      </div>

      <div className={styles.browse}>
        <div className={styles.browseHead}>
          <p className={styles.browseLabel}>Explore by department</p>
          <Link href="/products" className={styles.browseAll} onClick={onShop}>
            View all <ArrowRight size={13} aria-hidden />
          </Link>
        </div>
        <ul className={styles.categories}>
          {categories.map((category) => (
            <li key={category.slug}>
              <Link
                href={`/products?category=${category.slug}`}
                className={styles.category}
                onClick={onShop}
              >
                <span className={styles.categoryVisual} aria-hidden="true">
                  <Image
                    src={category.image}
                    alt=""
                    fill
                    sizes="(max-width: 640px) 45vw, 240px"
                    className={styles.categoryImage}
                  />
                  <span className={styles.categoryOverlay} />
                </span>
                <span className={styles.categoryBody}>
                  <span className={styles.categoryName}>{category.label}</span>
                  <span className={styles.categoryBlurb}>{category.blurb}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
