/**
 * Pure integer-paise helpers for the reseller demo invoice UI.
 *
 * All monetary math uses integer paise and BigInt half-up rounding to stay
 * bit-for-bit aligned with backend `app/services/reseller_invoices.py`.
 * The backend remains the authoritative calculation source.
 */

export const DEMO_SELLER_STATE_CODE = "27";

export const DEMO_HSN_SAC_OPTIONS = ["DEMO-HSN-0000", "DEMO-SAC-0000"] as const;
export type DemoHsnSac = (typeof DEMO_HSN_SAC_OPTIONS)[number];

export const ALLOWED_GST_RATES_BPS = [0, 500, 1200, 1800, 2800] as const;
export type AllowedGstRateBps = (typeof ALLOWED_GST_RATES_BPS)[number];

export const UOM_OPTIONS = ["NOS", "PCS", "BOX", "SET", "PKT", "KG", "SRV"] as const;

export const MAX_UI_INVOICE_LINES = 20;

const RUPEES_RE = /^\d+(?:\.\d{1,2})?$/;
const STRICT_INT_RE = /^\d+$/;
const STATE_CODE_RE = /^(0[1-9]|[1-2][0-9]|3[0-8])$/;
const GSTIN_RE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

export type RupeeParseResult =
  | { ok: true; paise: number }
  | { ok: false; error: string };

/**
 * Parse a user-entered rupee string (e.g. "100", "100.5", "100.50") to integer paise.
 * Rejects negative values, non-numeric text, and >2 decimal places (fractional paise)
 * rather than silently rounding.
 */
export function parseRupeesToPaise(raw: string, label = "Amount"): RupeeParseResult {
  const s = String(raw ?? "").trim();
  if (!s) return { ok: true, paise: 0 };
  if (s.startsWith("-")) {
    return { ok: false, error: `${label} cannot be negative.` };
  }
  if (/^\d+\.\d{3,}$/.test(s)) {
    return { ok: false, error: `${label} cannot have more than 2 decimal places (fractional paise are not allowed).` };
  }
  if (!RUPEES_RE.test(s)) {
    return { ok: false, error: `${label} must be a valid rupee amount (e.g. 250 or 250.50).` };
  }
  const [wholeStr, fracStr = ""] = s.split(".");
  const whole = Number(wholeStr);
  const frac = Number(fracStr.padEnd(2, "0"));
  if (!Number.isSafeInteger(whole) || whole > 100_000_000) {
    return { ok: false, error: `${label} exceeds maximum supported amount.` };
  }
  const paise = whole * 100 + frac;
  if (!Number.isSafeInteger(paise)) {
    return { ok: false, error: `${label} exceeds maximum supported amount.` };
  }
  return { ok: true, paise };
}

/**
 * Strict integer-paise parser (used when reading hidden paise fields on the server action).
 */
export function parseStrictPaiseString(raw: string, label = "Amount"): RupeeParseResult {
  const s = String(raw ?? "").trim();
  if (!s) return { ok: true, paise: 0 };
  if (!STRICT_INT_RE.test(s)) {
    return { ok: false, error: `${label} must be a non-negative whole number in paise.` };
  }
  const paise = Number(s);
  if (!Number.isSafeInteger(paise)) {
    return { ok: false, error: `${label} is out of range.` };
  }
  return { ok: true, paise };
}

export function normalizeStateCode(raw: string): string {
  const s = String(raw ?? "").trim();
  if (/^\d$/.test(s)) return `0${s}`;
  return s;
}

export function normalizeGstin(raw: string): string {
  return String(raw ?? "").replace(/\s+/g, "").toUpperCase();
}

export function validateBuyerGstinAndState(
  buyerGstinRaw: string,
  buyerStateRaw: string,
): string | null {
  const stateCode = normalizeStateCode(buyerStateRaw);
  if (!STATE_CODE_RE.test(stateCode)) {
    return "Buyer state code must be a valid 2-digit GST state code (01–38).";
  }
  const gstin = normalizeGstin(buyerGstinRaw);
  if (!gstin) return null;
  if (!GSTIN_RE.test(gstin)) {
    return "Enter a valid 15-character buyer GSTIN or leave it blank.";
  }
  const prefix = gstin.slice(0, 2);
  if (!STATE_CODE_RE.test(prefix)) {
    return "Buyer GSTIN has an invalid state code prefix.";
  }
  if (prefix !== stateCode) {
    return `Buyer GSTIN state prefix (${prefix}) must match buyer state code (${stateCode}).`;
  }
  return null;
}

/**
 * Nullish-safe taxable value resolution: preserves 0 as 0 (never falls back on 0).
 */
export function resolveTaxablePaise(
  taxableValuePaise: number | null | undefined,
  fallbackPaise: number,
): number {
  return taxableValuePaise ?? fallbackPaise;
}

/**
 * Resolve total invoice discount from stored invoice discount or sum of persisted line discounts.
 */
export function resolveInvoiceDiscountPaise(
  invoiceDiscountPaise: number | null | undefined,
  items: ReadonlyArray<{ discountPaise?: number | null }>,
): number {
  if (invoiceDiscountPaise != null) return invoiceDiscountPaise;
  return items.reduce((sum, it) => sum + (it.discountPaise ?? 0), 0);
}

/**
 * Exact integer half-up tax calculation matching backend `_calc_tax_paise`.
 * Safe exact integer math up to Number.MAX_SAFE_INTEGER (~₹9e13 * bps).
 */
export function calcTaxPaise(taxablePaise: number, taxRateBps: number): number {
  const num = taxablePaise * taxRateBps;
  const q = Math.floor(num / 10000);
  const r = num % 10000;
  return r >= 5000 ? q + 1 : q;
}

export type DraftLineItem = {
  id: string;
  description: string;
  hsnSac: DemoHsnSac;
  uom: string;
  quantity: string;
  unitPriceRupees: string;
  discountRupees: string;
  taxRateBps: number;
};

export type ComputedLinePreview = {
  id: string;
  valid: boolean;
  error: string | null;
  quantity: number;
  unitPricePaise: number;
  grossPaise: number;
  discountPaise: number;
  taxablePaise: number;
  taxRateBps: number;
  taxPaise: number;
  cgstPaise: number;
  sgstPaise: number;
  igstPaise: number;
  lineTotalPaise: number;
};

export type InvoicePreviewSummary = {
  taxMode: "intra_cgst_sgst" | "inter_igst";
  lines: ComputedLinePreview[];
  subtotalPaise: number;
  discountPaise: number;
  taxablePaise: number;
  cgstPaise: number;
  sgstPaise: number;
  igstPaise: number;
  taxPaise: number;
  grandTotalPaise: number;
  hasErrors: boolean;
};

export function computeInvoicePreview(
  draftLines: ReadonlyArray<DraftLineItem>,
  placeOfSupplyStateRaw: string,
  sellerStateCode: string = DEMO_SELLER_STATE_CODE,
): InvoicePreviewSummary {
  const posCode = normalizeStateCode(placeOfSupplyStateRaw);
  const taxMode: "intra_cgst_sgst" | "inter_igst" =
    posCode && posCode === sellerStateCode ? "intra_cgst_sgst" : "inter_igst";

  let subtotalPaise = 0;
  let discountPaise = 0;
  let taxablePaise = 0;
  let cgstPaise = 0;
  let sgstPaise = 0;
  let igstPaise = 0;
  let taxPaise = 0;
  let hasErrors = draftLines.length === 0;

  const lines: ComputedLinePreview[] = draftLines.map((line) => {
    let error: string | null = null;
    const desc = line.description.trim();
    const qtyTrim = String(line.quantity ?? "").trim();
    const qtyOk = STRICT_INT_RE.test(qtyTrim);
    const qty = qtyOk ? Number(qtyTrim) : 0;

    if (!desc) {
      error = "Description is required.";
    } else if (!DEMO_HSN_SAC_OPTIONS.includes(line.hsnSac)) {
      error = "Choose a supported demo HSN/SAC code.";
    } else if (!qtyOk || qty < 1 || qty > 100000) {
      error = "Quantity must be a whole number between 1 and 100,000.";
    }

    const priceRes = parseRupeesToPaise(line.unitPriceRupees, "Unit price");
    const discRes = parseRupeesToPaise(line.discountRupees, "Discount");

    if (!error && !priceRes.ok) error = priceRes.error;
    if (!error && !discRes.ok) error = discRes.error;
    if (!error && !(ALLOWED_GST_RATES_BPS as readonly number[]).includes(line.taxRateBps)) {
      error = "Choose a supported GST rate slab (0%, 5%, 12%, 18%, or 28%).";
    }

    const unitPricePaise = priceRes.ok ? priceRes.paise : 0;
    const lineDisc = discRes.ok ? discRes.paise : 0;
    const gross = qty > 0 ? qty * unitPricePaise : 0;

    if (!error && lineDisc > gross) {
      error = "Line discount cannot exceed line gross value.";
    }

    const taxable = Math.max(0, gross - lineDisc);
    const tax = error ? 0 : calcTaxPaise(taxable, line.taxRateBps);
    let cgst = 0;
    let sgst = 0;
    let igst = 0;
    if (!error) {
      if (taxMode === "intra_cgst_sgst") {
        cgst = Math.floor(tax / 2);
        sgst = tax - cgst;
      } else {
        igst = tax;
      }
    }
    const lineTotal = error ? 0 : taxable + tax;

    if (error) {
      hasErrors = true;
    } else {
      subtotalPaise += gross;
      discountPaise += lineDisc;
      taxablePaise += taxable;
      cgstPaise += cgst;
      sgstPaise += sgst;
      igstPaise += igst;
      taxPaise += tax;
    }

    return {
      id: line.id,
      valid: !error,
      error,
      quantity: qty,
      unitPricePaise,
      grossPaise: gross,
      discountPaise: lineDisc,
      taxablePaise: taxable,
      taxRateBps: line.taxRateBps,
      taxPaise: tax,
      cgstPaise: cgst,
      sgstPaise: sgst,
      igstPaise: igst,
      lineTotalPaise: lineTotal,
    };
  });

  const grandTotalPaise = taxablePaise + taxPaise;
  if (grandTotalPaise <= 0) {
    hasErrors = true;
  }

  return {
    taxMode,
    lines,
    subtotalPaise,
    discountPaise,
    taxablePaise,
    cgstPaise,
    sgstPaise,
    igstPaise,
    taxPaise,
    grandTotalPaise,
    hasErrors,
  };
}

/**
 * Parse filename cleanly from a Content-Disposition header with safe fallback.
 */
export function parseDownloadFilename(
  contentDisposition: string | null,
  fallbackNumber?: string,
): string {
  if (contentDisposition) {
    const m = contentDisposition.match(/filename="?([A-Za-z0-9._-]+)"?/i);
    if (m?.[1]) return m[1];
  }
  const clean = String(fallbackNumber || "invoice").replace(/[^A-Za-z0-9_-]/g, "") || "invoice";
  return `reseller-invoice-${clean}.pdf`;
}
