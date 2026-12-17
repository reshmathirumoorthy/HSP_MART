"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { Check, FilePlus2, ShoppingBag, Sparkles } from "lucide-react";
import { formatPrice, productPriceLabel, type Product } from "@/data/products";
import { isInStock } from "@/lib/productAvailability";
import {
  canQuickAdd,
  getQuickAddCustomization,
  isProductCustomizable,
  requiresProductBuildFlow,
} from "@/lib/productModel";
import { ProductVisual } from "@/components/ProductVisual";
import { displayName } from "@/lib/displayName";
import { WishlistButton } from "@/components/discovery/WishlistButton";
import { useCart } from "@/context/CartContext";
import { useQuoteSheet } from "@/context/QuoteSheetContext";
import discovery from "./discovery/discovery.module.css";
import styles from "./CatalogueProductCard.module.css";

type Props = {
  product: Product;
  onWishlistRemoved?: (product: Product, previousIndex: number) => void;
  actions?: ReactNode;
};

export function CatalogueProductCard({ product, onWishlistRemoved, actions }: Props) {
  const { addToCart, openCart } = useCart();
  const sheet = useQuoteSheet();
  const inStock = isInStock(product);
  const quickAdd = canQuickAdd(product);
  const buildFlow = requiresProductBuildFlow(product);
  const customizable = isProductCustomizable(product);
  const onRequest = Boolean(product.priceOnRequest) || product.price <= 0;
  const onSheet = sheet.has(product.slug);
  const productHref = buildFlow
    ? `/products/${product.slug}#customize`
    : `/products/${product.slug}`;
  const showCompareAt =
    typeof product.compareAtPrice === "number" &&
    product.compareAtPrice > product.price;

  const metaParts: string[] = [];
  if (product.subcategory) {
    metaParts.push(product.subcategory);
  } else if (product.category) {
    metaParts.push(product.category);
  }
  if (onRequest) {
    metaParts.push("Made to order");
  } else if (product.minOrderQuantity && product.minOrderQuantity > 1) {
    metaParts.push(`Min. ${product.minOrderQuantity}`);
  }
  const metaLine = metaParts.join(" · ");

  const handleQuickAdd = () => {
    if (!quickAdd) return;
    const ok = addToCart(product.id, 1, getQuickAddCustomization(product));
    if (ok) openCart();
  };

  return (
    <article className={styles.card} data-on-sheet={onSheet || undefined}>
      <div className={styles.figure}>
        <Link
          href={productHref}
          className={styles.figureLink}
          aria-label={`View ${product.name}`}
        >
          <ProductVisual
            product={product}
            featured={product.featured}
            variant="card"
            sizes="(max-width: 640px) 50vw, (max-width: 1120px) 33vw, 25vw"
          />
        </Link>

        <div className={styles.topBadges}>
          {!inStock ? <span className={styles.flag}>Out of stock</span> : null}
          {inStock && customizable ? (
            <span className={styles.customBadge}>
              <Sparkles size={11} aria-hidden />
              Personalise
            </span>
          ) : null}
        </div>

        {onSheet ? (
          <span className={styles.stamp} aria-label="Added to quote request">
            <Check size={12} aria-hidden />
            In your quote
          </span>
        ) : null}

        <div className={styles.wish}>
          <WishlistButton product={product} onRemoved={onWishlistRemoved} />
        </div>
      </div>

      <div className={styles.body}>
        <p className={styles.meta}>{metaLine || (inStock ? "Ready to dispatch" : "Unavailable")}</p>

        <h3 className={styles.name}>
          <Link href={productHref}>{displayName(product.name)}</Link>
        </h3>

        <div className={styles.priceRow}>
          <p className={onRequest ? styles.priceRequest : styles.price} data-num>
            {onRequest ? "On request" : productPriceLabel(product)}
          </p>
          {showCompareAt ? (
            <p className={styles.compareAt} data-num>
              {formatPrice(product.compareAtPrice!, product.currency)}
            </p>
          ) : null}
        </div>

        <div className={styles.actions}>
          <button
            type="button"
            className={styles.quoteBtn}
            data-active={onSheet || undefined}
            aria-pressed={onSheet}
            aria-label={onSheet ? `${product.name} is in your quote` : `Add ${product.name} to quote`}
            onClick={() => (onSheet ? sheet.open() : sheet.add(product.slug))}
          >
            {onSheet ? <Check size={14} aria-hidden /> : <FilePlus2 size={14} aria-hidden />}
            <span>{onSheet ? "In quote" : "Quote"}</span>
          </button>
          {quickAdd ? (
            <button
              type="button"
              className={styles.buyBtn}
              onClick={handleQuickAdd}
              aria-label={`Add ${product.name} to cart`}
            >
              <ShoppingBag size={14} aria-hidden />
              <span>Add to cart</span>
            </button>
          ) : (
            <Link href={productHref} className={styles.buyLink}>
              <span>View details</span>
            </Link>
          )}
        </div>

        {actions ? <div className={discovery.cardActionSlot}>{actions}</div> : null}
      </div>
    </article>
  );
}
