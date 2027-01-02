"use client";

import Image, { type ImageProps } from "next/image";

/** next/image wrapper for catalogue photos (self-hosted in /images/catalog). */
export function CatalogImage({ alt, ...props }: ImageProps) {
  return <Image alt={alt} {...props} />;
}
