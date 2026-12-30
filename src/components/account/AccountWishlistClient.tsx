"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import type { Product } from "@/data/products";
import { EmptyState } from "@/components/EmptyState";
import { WishlistProductCard } from "@/components/discovery/WishlistProductCard";
import { useWishlist } from "@/context/WishlistContext";
import { useCart } from "@/context/CartContext";
import wishlistStyles from "@/components/discovery/wishlist.module.css";
import styles from "./account.module.css";

const UNDO_MS = 5000;

type PendingUndo = {
  productId: string;
  productName: string;
  index: number;
};

export function AccountWishlistClient() {
  const { products, hydrated, count, restoreToWishlist } = useWishlist();
  const { addToCart, openCart } = useCart();
  const [pendingUndo, setPendingUndo] = useState<PendingUndo | null>(null);
  const undoTimerRef = useRef<number | null>(null);

  const clearUndoTimer = useCallback(() => {
    if (undoTimerRef.current !== null) {
      window.clearTimeout(undoTimerRef.current);
      undoTimerRef.current = null;
    }
  }, []);

  const dismissUndo = useCallback(() => {
    clearUndoTimer();
    setPendingUndo(null);
  }, [clearUndoTimer]);

  const queueUndo = useCallback(
    (product: Product, previousIndex: number) => {
      clearUndoTimer();
      setPendingUndo({
        productId: product.id,
        productName: product.name,
        index: previousIndex,
      });
      undoTimerRef.current = window.setTimeout(() => {
        setPendingUndo(null);
        undoTimerRef.current = null;
      }, UNDO_MS);
    },
    [clearUndoTimer],
  );

  useEffect(() => () => clearUndoTimer(), [clearUndoTimer]);

  const handleUndo = () => {
    if (!pendingUndo) return;
    restoreToWishlist(pendingUndo.productId, pendingUndo.index);
    dismissUndo();
  };

  if (!hydrated) {
    return (
      <div className={styles.content} aria-busy="true" aria-label="Loading wishlist">
        <div className={styles.skeletonGrid}>
          <div className={styles.skeletonCard} />
          <div className={styles.skeletonCard} />
          <div className={styles.skeletonCard} />
        </div>
      </div>
    );
  }

  if (products.length === 0) {
    return (
      <EmptyState
        label="Wishlist"
        title="Your wishlist is empty"
        copy="Products you save stay on this device. Browse the catalogue and use the heart on a product to keep it here."
        compact
      >
        <Link href="/products" className="btn btn--dark">
          Browse products
        </Link>
      </EmptyState>
    );
  }

  return (
    <div className={styles.content}>
      <div className={styles.cardTop}>
        <p className={styles.note}>
          {count} saved product{count === 1 ? "" : "s"} from your wishlist. Same
          list as the full wishlist page.
        </p>
        <Link href="/wishlist" className={styles.viewAll}>
          Open full wishlist page
        </Link>
      </div>

      <ul className={styles.accountWishlistGrid}>
        {products.map((product) => (
          <li key={product.id} className={wishlistStyles.gridItem}>
            <WishlistProductCard
              product={product}
              onWishlistRemoved={queueUndo}
              addToCart={addToCart}
              openCart={openCart}
            />
          </li>
        ))}
      </ul>

      {pendingUndo ? (
        <div className={wishlistStyles.undoBar} role="status">
          <p className={wishlistStyles.undoCopy}>
            Removed <strong>{pendingUndo.productName}</strong> from your
            wishlist.
          </p>
          <div className={wishlistStyles.undoActions}>
            <button
              type="button"
              className={`${wishlistStyles.undoBtn} ${wishlistStyles.undoBtnSolid}`}
              onClick={handleUndo}
            >
              Undo
            </button>
            <button
              type="button"
              className={wishlistStyles.undoBtn}
              onClick={dismissUndo}
            >
              Dismiss
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
