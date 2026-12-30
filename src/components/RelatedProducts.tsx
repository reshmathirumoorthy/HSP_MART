import type { Product } from "@/data/products";
import { CatalogueProductCard } from "@/components/CatalogueProductCard";
import styles from "./RelatedProducts.module.css";

type Props = {
  products: Product[];
  label?: string;
  title?: string;
  headingId?: string;
};

export function RelatedProducts({
  products,
  label = "Curated companions",
  title = "Related products",
  headingId = "related-heading",
}: Props) {
  if (products.length === 0) return null;

  return (
    <section className={styles.section} aria-labelledby={headingId}>
      <div className={styles.inner}>
        <header className={styles.header}>
          <div>
            {label ? <p className={styles.label}>{label}</p> : null}
            <h2 id={headingId} className={styles.title}>
              {title}
            </h2>
          </div>
        </header>
        <ul className={styles.grid}>
          {products.map((product) => (
            <li key={product.id}>
              <CatalogueProductCard product={product} />
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
