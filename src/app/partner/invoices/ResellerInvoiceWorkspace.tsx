"use client";

import { useCallback, useMemo, useRef, useState, useTransition } from "react";
import { Badge, Card, Flash, btnCls, inputCls } from "@/components/portal/ui";
import { formatINR } from "@/lib/commerce/pricing";
import {
  ALLOWED_GST_RATES_BPS,
  DEMO_HSN_SAC_OPTIONS,
  DEMO_SELLER_STATE_CODE,
  MAX_UI_INVOICE_LINES,
  UOM_OPTIONS,
  computeInvoicePreview,
  normalizeGstin,
  normalizeStateCode,
  parseDownloadFilename,
  resolveInvoiceDiscountPaise,
  resolveTaxablePaise,
  validateBuyerGstinAndState,
  type DemoHsnSac,
  type DraftLineItem,
} from "./invoiceMath";
import styles from "../partner-pages.module.css";

export type InvoiceSummary = {
  id: string;
  number: string;
  issueDate: string;
  status: string;
  buyerName: string;
  buyerEmail?: string | null;
  buyerPhone?: string | null;
  subtotalPaise: number;
  discountPaise?: number | null;
  taxableValuePaise?: number | null;
  taxPaise: number;
  totalPaise: number;
  currency: string;
  isDemo?: boolean;
  demoWatermark?: string | null;
  taxMode?: string | null;
};

export type InvoiceDetailRecord = InvoiceSummary & {
  buyerAddress?: string | null;
  buyerGstin?: string | null;
  buyerStateCode?: string | null;
  placeOfSupplyStateCode?: string | null;
  placeOfSupplyName?: string | null;
  sellerName?: string | null;
  sellerAddress?: string | null;
  sellerGstin?: string | null;
  sellerStateCode?: string | null;
  notes?: string | null;
  cgstPaise?: number | null;
  sgstPaise?: number | null;
  igstPaise?: number | null;
  reverseCharge?: boolean;
};

export type InvoiceDetailItem = {
  id: string;
  description: string;
  hsnSac?: string | null;
  uom?: string | null;
  quantity: number;
  unitPricePaise: number;
  discountPaise?: number | null;
  taxableValuePaise?: number | null;
  taxRateBps?: number | null;
  cgstPaise?: number | null;
  sgstPaise?: number | null;
  igstPaise?: number | null;
  lineSubtotalPaise: number;
  lineTaxPaise: number;
  lineTotalPaise: number;
};

export type InvoiceDetailResponse = {
  invoice: InvoiceDetailRecord;
  items: InvoiceDetailItem[];
};

type Props = {
  initialInvoices: InvoiceSummary[];
  initialError?: string;
  initialOk?: string;
  defaultIssueDate: string;
  createAction: (formData: FormData) => Promise<void>;
};

const STATE_CODE_RE = /^(0[1-9]|[1-2][0-9]|3[0-8])$/;

function makeLine(id: string): DraftLineItem {
  return {
    id,
    description: "",
    hsnSac: "DEMO-HSN-0000",
    uom: "NOS",
    quantity: "1",
    unitPriceRupees: "100.00",
    discountRupees: "0.00",
    taxRateBps: 1800,
  };
}

function taxModeLabel(taxMode?: string | null): string {
  if (taxMode === "intra_cgst_sgst") return "Intra-state (CGST + SGST)";
  if (taxMode === "inter_igst") return "Inter-state (IGST)";
  return taxMode || "—";
}

export function ResellerInvoiceWorkspace({
  initialInvoices,
  initialError,
  initialOk,
  defaultIssueDate,
  createAction,
}: Props) {
  const nextLineSeq = useRef(2);
  const [lines, setLines] = useState<DraftLineItem[]>(() => [makeLine("line-1")]);
  const [buyerName, setBuyerName] = useState("");
  const [buyerEmail, setBuyerEmail] = useState("");
  const [buyerPhone, setBuyerPhone] = useState("");
  const [buyerGstin, setBuyerGstin] = useState("");
  const [buyerAddress, setBuyerAddress] = useState("");
  const [buyerStateCode, setBuyerStateCode] = useState("27");
  const [placeOfSupplyStateCode, setPlaceOfSupplyStateCode] = useState("27");
  const [placeOfSupplyName, setPlaceOfSupplyName] = useState("Maharashtra");
  const [issueDate, setIssueDate] = useState(defaultIssueDate);
  const [notes, setNotes] = useState("");
  const [reverseCharge, setReverseCharge] = useState(false);

  const [formError, setFormError] = useState<string | null>(null);
  const [showValidation, setShowValidation] = useState(false);
  const [isSubmitting, startSubmitTransition] = useTransition();

  // On-demand detail cache scoped strictly to current component session
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});
  const [detailsCache, setDetailsCache] = useState<Record<string, InvoiceDetailResponse>>({});
  const [loadingDetailIds, setLoadingDetailIds] = useState<Record<string, boolean>>({});
  const [detailErrors, setDetailErrors] = useState<Record<string, string>>({});
  const inFlightRef = useRef<Set<string>>(new Set());

  // PDF download & print state per invoice
  const [pdfBusy, setPdfBusy] = useState<Record<string, "download" | "print" | null>>({});
  const [pdfErrors, setPdfErrors] = useState<Record<string, string>>({});
  const [printTargetId, setPrintTargetId] = useState<string | null>(null);

  const effectivePos = placeOfSupplyStateCode.trim() || buyerStateCode.trim();
  const preview = useMemo(
    () => computeInvoicePreview(lines, effectivePos, DEMO_SELLER_STATE_CODE),
    [lines, effectivePos],
  );

  const gstinStateError = useMemo(() => {
    if (!buyerStateCode.trim() && !buyerGstin.trim()) return null;
    return validateBuyerGstinAndState(buyerGstin, buyerStateCode);
  }, [buyerGstin, buyerStateCode]);

  const addLine = useCallback(() => {
    setLines((prev) => {
      if (prev.length >= MAX_UI_INVOICE_LINES) return prev;
      const id = `line-${nextLineSeq.current++}`;
      return [...prev, makeLine(id)];
    });
  }, []);

  const removeLine = useCallback((id: string) => {
    setLines((prev) => {
      if (prev.length <= 1) return prev;
      return prev.filter((item) => item.id !== id);
    });
  }, []);

  const updateLine = useCallback(
    <K extends keyof DraftLineItem>(id: string, key: K, value: DraftLineItem[K]) => {
      setLines((prev) => prev.map((item) => (item.id === id ? { ...item, [key]: value } : item)));
    },
    [],
  );

  const validateBeforeSubmit = useCallback((): string | null => {
    if (!buyerName.trim()) return "Buyer name is required.";
    if (!buyerAddress.trim()) return "Buyer address is required.";
    const gstErr = validateBuyerGstinAndState(buyerGstin, buyerStateCode);
    if (gstErr) return gstErr;
    const pos = normalizeStateCode(effectivePos);
    if (!STATE_CODE_RE.test(pos)) {
      return "Place of supply state code must be a valid 2-digit GST state code (01–38).";
    }
    if (!issueDate.trim()) return "Issue date is required.";
    const firstBadLine = preview.lines.findIndex((l) => !l.valid);
    if (firstBadLine !== -1) {
      return `Line item ${firstBadLine + 1}: ${preview.lines[firstBadLine].error}`;
    }
    if (preview.grandTotalPaise <= 0) {
      return "Invoice grand total must be greater than ₹0.00.";
    }
    return null;
  }, [buyerAddress, buyerGstin, buyerName, buyerStateCode, effectivePos, issueDate, preview]);

  const handleSubmit = useCallback(
    (e: React.FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      if (isSubmitting) return;
      setShowValidation(true);
      const err = validateBeforeSubmit();
      if (err) {
        setFormError(err);
        return;
      }
      setFormError(null);
      const formData = new FormData(e.currentTarget);
      // Normalize GSTIN & state codes consistently before submitting
      formData.set("buyerGstin", normalizeGstin(buyerGstin));
      formData.set("buyerStateCode", normalizeStateCode(buyerStateCode));
      formData.set("placeOfSupplyStateCode", normalizeStateCode(effectivePos));
      startSubmitTransition(async () => {
        await createAction(formData);
      });
    },
    [buyerGstin, buyerStateCode, createAction, effectivePos, isSubmitting, validateBeforeSubmit],
  );

  const loadInvoiceDetail = useCallback(
    async (invoiceId: string, forceRefresh = false) => {
      if (!forceRefresh && detailsCache[invoiceId]) return;
      if (inFlightRef.current.has(invoiceId)) return;

      inFlightRef.current.add(invoiceId);
      setLoadingDetailIds((prev) => ({ ...prev, [invoiceId]: true }));
      setDetailErrors((prev) => {
        const next = { ...prev };
        delete next[invoiceId];
        return next;
      });

      try {
        const res = await fetch(`/api/partner/invoices/${encodeURIComponent(invoiceId)}`, {
          method: "GET",
          credentials: "same-origin",
          cache: "no-store",
          headers: { accept: "application/json", "x-hsp-client": "storefront" },
        });
        const text = await res.text();
        if (!res.ok) {
          let detail = "Could not load invoice details.";
          try {
            const parsed = JSON.parse(text);
            if (typeof parsed?.detail === "string") detail = parsed.detail;
          } catch {}
          throw new Error(detail);
        }
        const parsed = JSON.parse(text) as InvoiceDetailResponse;
        setDetailsCache((prev) => ({ ...prev, [invoiceId]: parsed }));
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : "Could not load invoice details.";
        setDetailErrors((prev) => ({ ...prev, [invoiceId]: msg }));
      } finally {
        inFlightRef.current.delete(invoiceId);
        setLoadingDetailIds((prev) => ({ ...prev, [invoiceId]: false }));
      }
    },
    [detailsCache],
  );

  const toggleDetails = useCallback(
    (invoiceId: string) => {
      setExpandedIds((prev) => {
        const willOpen = !prev[invoiceId];
        if (willOpen) {
          void loadInvoiceDetail(invoiceId);
        }
        return { ...prev, [invoiceId]: willOpen };
      });
    },
    [loadInvoiceDetail],
  );

  const fetchAuthorizedPdf = useCallback(async (invoiceId: string, fallbackNumber: string) => {
    const res = await fetch(`/api/partner/invoices/${encodeURIComponent(invoiceId)}/pdf`, {
      method: "GET",
      credentials: "same-origin",
      cache: "no-store",
      headers: { accept: "application/pdf", "x-hsp-client": "storefront" },
    });
    if (!res.ok) {
      let detail = "Could not generate invoice PDF.";
      try {
        const parsed = await res.json();
        if (typeof parsed?.detail === "string") detail = parsed.detail;
      } catch {}
      throw new Error(detail);
    }
    const contentType = res.headers.get("content-type") || "";
    if (!contentType.toLowerCase().includes("application/pdf")) {
      throw new Error("Server did not return a PDF document.");
    }
    const blob = await res.blob();
    const filename = parseDownloadFilename(res.headers.get("content-disposition"), fallbackNumber);
    return { blob, filename };
  }, []);

  const handleDownloadPdf = useCallback(
    async (invoiceId: string, invoiceNumber: string) => {
      if (pdfBusy[invoiceId]) return;
      setPdfBusy((prev) => ({ ...prev, [invoiceId]: "download" }));
      setPdfErrors((prev) => {
        const next = { ...prev };
        delete next[invoiceId];
        return next;
      });
      try {
        const { blob, filename } = await fetchAuthorizedPdf(invoiceId, invoiceNumber);
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        a.rel = "noopener";
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : "PDF download failed.";
        setPdfErrors((prev) => ({ ...prev, [invoiceId]: msg }));
      } finally {
        setPdfBusy((prev) => ({ ...prev, [invoiceId]: null }));
      }
    },
    [fetchAuthorizedPdf, pdfBusy],
  );

  const handlePrintPdf = useCallback(
    async (invoiceId: string, invoiceNumber: string) => {
      if (pdfBusy[invoiceId]) return;
      setPdfBusy((prev) => ({ ...prev, [invoiceId]: "print" }));
      setPdfErrors((prev) => {
        const next = { ...prev };
        delete next[invoiceId];
        return next;
      });
      try {
        const { blob } = await fetchAuthorizedPdf(invoiceId, invoiceNumber);
        const url = URL.createObjectURL(blob);
        const win = window.open(url, "_blank");
        if (win) {
          win.addEventListener(
            "load",
            () => {
              try {
                win.focus();
                win.print();
              } catch {}
            },
            { once: true },
          );
          window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
        } else {
          // Popup blocked: fall back to @media print-isolated invoice sheet
          URL.revokeObjectURL(url);
          setPrintTargetId(invoiceId);
          window.setTimeout(() => {
            window.print();
            setPrintTargetId(null);
          }, 50);
        }
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : "Could not open invoice for printing.";
        setPdfErrors((prev) => ({ ...prev, [invoiceId]: msg }));
      } finally {
        setPdfBusy((prev) => ({ ...prev, [invoiceId]: null }));
      }
    },
    [fetchAuthorizedPdf, pdfBusy],
  );

  return (
    <div className={styles.stack}>
      <div className={`${styles.callout} ${styles.calloutWarn} ${styles.noPrint}`}>
        <p className={styles.calloutTitle}>Demo Mode Notice</p>
        <span>
          <strong>DEMO MODE:</strong> Demo invoices use synthetic seller/tax fixtures only and display{" "}
          <strong>DEMO - NOT A TAX INVOICE</strong> on screen and on every PDF page. Real GST invoice issuance is
          disabled until authoritative seller and product GST configuration is supplied.
        </span>
      </div>

      <div className={styles.noPrint}>
        <Flash error={formError || initialError || undefined} ok={initialOk} />
      </div>

      <div className={styles.noPrint}>
        <Card title="Create demo end-customer invoice">
          <form onSubmit={handleSubmit} noValidate className={styles.formStack}>
            <div className={styles.invoiceHeaderGrid}>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Buyer name *</span>
                <input
                  name="buyerName"
                  value={buyerName}
                  onChange={(e) => setBuyerName(e.target.value)}
                  className={inputCls}
                  required
                />
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Buyer email</span>
                <input
                  name="buyerEmail"
                  type="email"
                  value={buyerEmail}
                  onChange={(e) => setBuyerEmail(e.target.value)}
                  className={inputCls}
                />
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Buyer phone</span>
                <input
                  name="buyerPhone"
                  value={buyerPhone}
                  onChange={(e) => setBuyerPhone(e.target.value)}
                  className={inputCls}
                />
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Buyer GSTIN (optional)</span>
                <input
                  name="buyerGstin"
                  value={buyerGstin}
                  onChange={(e) => setBuyerGstin(e.target.value)}
                  placeholder="e.g. 27ABCDE1234F1Z5"
                  aria-invalid={Boolean(showValidation && gstinStateError)}
                  className={`${inputCls} uppercase`}
                />
              </label>
              <label className={`${styles.field} ${styles.spanFull}`}>
                <span className={styles.fieldLabel}>Buyer address *</span>
                <input
                  name="buyerAddress"
                  value={buyerAddress}
                  onChange={(e) => setBuyerAddress(e.target.value)}
                  className={inputCls}
                  required
                />
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Buyer state code (01–38) *</span>
                <input
                  name="buyerStateCode"
                  value={buyerStateCode}
                  onChange={(e) => setBuyerStateCode(e.target.value)}
                  placeholder="27"
                  maxLength={2}
                  aria-invalid={Boolean(showValidation && gstinStateError)}
                  className={inputCls}
                  required
                />
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Place of supply state code *</span>
                <input
                  name="placeOfSupplyStateCode"
                  value={placeOfSupplyStateCode}
                  onChange={(e) => setPlaceOfSupplyStateCode(e.target.value)}
                  placeholder="27"
                  maxLength={2}
                  className={inputCls}
                  required
                />
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Place of supply name *</span>
                <input
                  name="placeOfSupplyName"
                  value={placeOfSupplyName}
                  onChange={(e) => setPlaceOfSupplyName(e.target.value)}
                  placeholder="Maharashtra"
                  className={inputCls}
                  required
                />
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Issue date *</span>
                <input
                  name="issueDate"
                  type="date"
                  value={issueDate}
                  onChange={(e) => setIssueDate(e.target.value)}
                  className={inputCls}
                  required
                />
              </label>
              <label className={`${styles.field} ${styles.spanFull}`}>
                <span className={styles.fieldLabel}>Notes</span>
                <input
                  name="notes"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className={inputCls}
                />
              </label>
            </div>

            {gstinStateError && (showValidation || buyerGstin.trim().length >= 2) ? (
              <p role="alert" className={styles.inlineError}>
                {gstinStateError}
              </p>
            ) : null}

            <label className={styles.checkboxRow}>
              <input
                type="checkbox"
                name="reverseCharge"
                checked={reverseCharge}
                onChange={(e) => setReverseCharge(e.target.checked)}
              />
              <span>Reverse charge (demo flag)</span>
            </label>

            <div className={styles.lineItemsSection}>
              <div className={styles.lineItemsHeader}>
                <div>
                  <p className={styles.calloutTitle}>Invoice line items ({lines.length}/{MAX_UI_INVOICE_LINES})</p>
                  <p className={styles.itemMeta}>
                    Enter amounts in rupees (up to 2 decimal places). Converted to exact integer paise for submission.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={addLine}
                  disabled={lines.length >= MAX_UI_INVOICE_LINES || isSubmitting}
                  className={styles.secondaryBtn}
                >
                  + Add Item
                </button>
              </div>

              <div className={styles.lineItemList}>
                {lines.map((line, index) => {
                  const computed = preview.lines[index];
                  const idx = index + 1;
                  const showErr = Boolean(
                    computed?.error &&
                      (showValidation ||
                        (computed.error.includes("decimal") ||
                          computed.error.includes("negative") ||
                          computed.error.includes("exceed"))),
                  );
                  return (
                    <fieldset key={line.id} className={styles.lineItemCard}>
                      <legend className={styles.srOnly}>Line item {idx}</legend>
                      <div className={styles.lineItemTopBar}>
                        <span className={styles.lineItemIndex}>Line {idx}</span>
                        <div className={styles.lineItemReadout}>
                          <span>Gross: {formatINR(computed?.grossPaise ?? 0)}</span>
                          <span>Disc: {formatINR(computed?.discountPaise ?? 0)}</span>
                          <span>Taxable: {formatINR(computed?.taxablePaise ?? 0)}</span>
                          <span>GST: {formatINR(computed?.taxPaise ?? 0)}</span>
                          <strong>Line total: {formatINR(computed?.lineTotalPaise ?? 0)}</strong>
                        </div>
                        <button
                          type="button"
                          onClick={() => removeLine(line.id)}
                          disabled={lines.length <= 1 || isSubmitting}
                          aria-label={`Remove line item ${idx}`}
                          className={styles.dangerGhostBtn}
                        >
                          Remove
                        </button>
                      </div>

                      <div className={styles.lineItemGrid}>
                        <label className={`${styles.field} ${styles.lineDescField}`}>
                          <span className={styles.fieldLabel}>Description *</span>
                          <input
                            name={`item_${idx}_description`}
                            value={line.description}
                            onChange={(e) => updateLine(line.id, "description", e.target.value)}
                            placeholder="e.g. Executive Leather Gift Hamper"
                            className={inputCls}
                            required
                          />
                        </label>
                        <label className={styles.field}>
                          <span className={styles.fieldLabel}>HSN/SAC (demo)</span>
                          <select
                            name={`item_${idx}_hsnSac`}
                            value={line.hsnSac}
                            onChange={(e) => updateLine(line.id, "hsnSac", e.target.value as DemoHsnSac)}
                            className={inputCls}
                          >
                            {DEMO_HSN_SAC_OPTIONS.map((code) => (
                              <option key={code} value={code}>
                                {code}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className={styles.field}>
                          <span className={styles.fieldLabel}>Unit</span>
                          <select
                            name={`item_${idx}_uom`}
                            value={line.uom}
                            onChange={(e) => updateLine(line.id, "uom", e.target.value)}
                            className={inputCls}
                          >
                            {UOM_OPTIONS.map((u) => (
                              <option key={u} value={u}>
                                {u}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className={styles.field}>
                          <span className={styles.fieldLabel}>Qty *</span>
                          <input
                            name={`item_${idx}_quantity`}
                            type="text"
                            inputMode="numeric"
                            value={line.quantity}
                            onChange={(e) => updateLine(line.id, "quantity", e.target.value)}
                            className={inputCls}
                            required
                          />
                        </label>
                        <label className={styles.field}>
                          <span className={styles.fieldLabel}>Unit price (₹) *</span>
                          <input
                            name={`item_${idx}_unitPriceRupees`}
                            type="text"
                            inputMode="decimal"
                            value={line.unitPriceRupees}
                            onChange={(e) => updateLine(line.id, "unitPriceRupees", e.target.value)}
                            placeholder="100.00"
                            className={inputCls}
                            required
                          />
                          <input
                            type="hidden"
                            name={`item_${idx}_unitPricePaise`}
                            value={String(computed?.unitPricePaise ?? 0)}
                          />
                        </label>
                        <label className={styles.field}>
                          <span className={styles.fieldLabel}>Discount (₹)</span>
                          <input
                            name={`item_${idx}_discountRupees`}
                            type="text"
                            inputMode="decimal"
                            value={line.discountRupees}
                            onChange={(e) => updateLine(line.id, "discountRupees", e.target.value)}
                            placeholder="0.00"
                            className={inputCls}
                          />
                          <input
                            type="hidden"
                            name={`item_${idx}_discountPaise`}
                            value={String(computed?.discountPaise ?? 0)}
                          />
                        </label>
                        <label className={styles.field}>
                          <span className={styles.fieldLabel}>GST rate</span>
                          <select
                            name={`item_${idx}_taxRateBps`}
                            value={String(line.taxRateBps)}
                            onChange={(e) => updateLine(line.id, "taxRateBps", Number(e.target.value))}
                            className={inputCls}
                          >
                            {ALLOWED_GST_RATES_BPS.map((bps) => (
                              <option key={bps} value={bps}>
                                {bps / 100}%
                              </option>
                            ))}
                          </select>
                        </label>
                      </div>

                      {showErr && computed?.error ? (
                        <p role="alert" className={styles.inlineError}>
                          {computed.error}
                        </p>
                      ) : null}
                    </fieldset>
                  );
                })}
              </div>
            </div>

            <div className={styles.invoiceSummaryPanel} aria-live="polite">
              <div className={styles.invoiceSummaryMeta}>
                <p className={styles.calloutTitle}>Live invoice preview</p>
                <p className={styles.itemMeta}>
                  Tax mode: <strong>{taxModeLabel(preview.taxMode)}</strong> (synthetic demo seller state{" "}
                  {DEMO_SELLER_STATE_CODE}; backend calculation is authoritative)
                </p>
              </div>
              <dl className={styles.totalsList}>
                <div>
                  <dt>Invoice subtotal</dt>
                  <dd>{formatINR(preview.subtotalPaise)}</dd>
                </div>
                <div>
                  <dt>Total discount</dt>
                  <dd>- {formatINR(preview.discountPaise)}</dd>
                </div>
                <div>
                  <dt>Total taxable value</dt>
                  <dd>{formatINR(preview.taxablePaise)}</dd>
                </div>
                <div>
                  <dt>CGST</dt>
                  <dd>{formatINR(preview.cgstPaise)}</dd>
                </div>
                <div>
                  <dt>SGST</dt>
                  <dd>{formatINR(preview.sgstPaise)}</dd>
                </div>
                <div>
                  <dt>IGST</dt>
                  <dd>{formatINR(preview.igstPaise)}</dd>
                </div>
                <div className={styles.totalsGrandRow}>
                  <dt>Grand total</dt>
                  <dd>{formatINR(preview.grandTotalPaise)}</dd>
                </div>
              </dl>
            </div>

            <div className={styles.formSubmitRow}>
              <button type="submit" disabled={isSubmitting} className={btnCls}>
                {isSubmitting ? "Creating demo invoice…" : "Create demo invoice"}
              </button>
            </div>
          </form>
        </Card>
      </div>

      <Card title="Issued demo invoices">
        {initialInvoices.length === 0 ? (
          <p className={styles.emptyState}>No invoices yet.</p>
        ) : (
          <div className={styles.itemList}>
            {initialInvoices.map((inv) => {
              const isExpanded = Boolean(expandedIds[inv.id]);
              const detailData = detailsCache[inv.id];
              const isLoading = Boolean(loadingDetailIds[inv.id]);
              const detailError = detailErrors[inv.id];
              const busyAction = pdfBusy[inv.id];
              const pdfError = pdfErrors[inv.id];
              const isPrintTarget = printTargetId === inv.id;

              return (
                <div
                  key={inv.id}
                  className={`${styles.itemRow} ${styles.invoiceCardRow} ${
                    printTargetId && !isPrintTarget ? styles.noPrint : ""
                  }`}
                >
                  <div className={`${styles.invoiceRowHeader} ${styles.noPrint}`}>
                    <div className={styles.itemMain}>
                      <span className={styles.itemTitle}>
                        {inv.number} <Badge tone="good">{inv.status}</Badge>{" "}
                        {inv.isDemo && <Badge tone="warn">DEMO</Badge>}
                      </span>
                      <span className={styles.itemMeta}>
                        {inv.issueDate} · {inv.buyerName} · {taxModeLabel(inv.taxMode)}
                      </span>
                      {inv.isDemo ? (
                        <span className={styles.demoInlineTag}>
                          {inv.demoWatermark || "DEMO - NOT A TAX INVOICE"}
                        </span>
                      ) : null}
                    </div>
                    <div className={styles.invoiceRowRight}>
                      <div className={styles.invoiceRowAmounts}>
                        <p className={styles.itemTitle}>{formatINR(inv.totalPaise)}</p>
                        <p className={styles.itemMeta}>
                          Taxable {formatINR(resolveTaxablePaise(inv.taxableValuePaise, inv.subtotalPaise))} · Tax{" "}
                          {formatINR(inv.taxPaise)}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => toggleDetails(inv.id)}
                        aria-expanded={isExpanded}
                        aria-controls={`invoice-detail-${inv.id}`}
                        className={styles.secondaryBtn}
                      >
                        {isExpanded ? "Hide details" : "View details"}
                      </button>
                    </div>
                  </div>

                  {isExpanded ? (
                    <div id={`invoice-detail-${inv.id}`} className={styles.invoiceDetailRegion}>
                      {isLoading && !detailData ? (
                        <p className={styles.itemMeta} role="status">
                          Loading invoice details…
                        </p>
                      ) : null}

                      {detailError ? (
                        <div role="alert" className={styles.detailErrorBox}>
                          <span>Could not load invoice detail: {detailError}</span>
                          <button
                            type="button"
                            onClick={() => void loadInvoiceDetail(inv.id, true)}
                            className={styles.secondaryBtn}
                          >
                            Retry
                          </button>
                        </div>
                      ) : null}

                      {detailData ? (
                        <InvoiceDetailSheet
                          detail={detailData}
                          busyAction={busyAction}
                          pdfError={pdfError}
                          onDownload={() => void handleDownloadPdf(inv.id, inv.number)}
                          onPrint={() => void handlePrintPdf(inv.id, inv.number)}
                        />
                      ) : null}
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}

function InvoiceDetailSheet({
  detail,
  busyAction,
  pdfError,
  onDownload,
  onPrint,
}: {
  detail: InvoiceDetailResponse;
  busyAction: "download" | "print" | null | undefined;
  pdfError?: string;
  onDownload: () => void;
  onPrint: () => void;
}) {
  const { invoice: inv, items } = detail;
  const totalDiscountPaise = resolveInvoiceDiscountPaise(inv.discountPaise, items);
  const totalTaxablePaise = resolveTaxablePaise(inv.taxableValuePaise, inv.subtotalPaise);

  return (
    <div className={styles.demoSheet}>
      {inv.isDemo ? (
        <div className={styles.demoBanner}>
          <p className={styles.demoWatermark}>{inv.demoWatermark || "DEMO - NOT A TAX INVOICE"}</p>
          <p className={styles.itemMeta}>
            Synthetic demo data only. Not a valid GST tax invoice. No IRN / e-invoice / e-way bill.
          </p>
        </div>
      ) : null}

      <div className={`${styles.sheetActionBar} ${styles.noPrint}`}>
        <button
          type="button"
          onClick={onDownload}
          disabled={Boolean(busyAction)}
          aria-label={`Download PDF for invoice ${inv.number}`}
          className={styles.secondaryBtn}
        >
          {busyAction === "download" ? "Downloading PDF…" : "Download PDF"}
        </button>
        <button
          type="button"
          onClick={onPrint}
          disabled={Boolean(busyAction)}
          aria-label={`Print invoice ${inv.number}`}
          className={styles.secondaryBtn}
        >
          {busyAction === "print" ? "Preparing print PDF…" : "Print invoice"}
        </button>
      </div>

      {pdfError ? (
        <p role="alert" className={`${styles.inlineError} ${styles.noPrint}`}>
          {pdfError}
        </p>
      ) : null}

      <div className={styles.sheetPartyGrid}>
        <div>
          <p className={styles.calloutTitle}>Seller {inv.isDemo ? "(DEMO)" : ""}</p>
          <p>{inv.sellerName || "—"}</p>
          <p>{inv.sellerAddress || "—"}</p>
          <p>GSTIN: {inv.sellerGstin || "—"}</p>
          <p>State: {inv.sellerStateCode || "—"}</p>
        </div>
        <div>
          <p className={styles.calloutTitle}>Buyer</p>
          <p>{inv.buyerName}</p>
          <p>{inv.buyerAddress || "—"}</p>
          <p>GSTIN: {inv.buyerGstin || "—"}</p>
          <p>State: {inv.buyerStateCode || "—"}</p>
        </div>
        <div>
          <p>
            <strong>Invoice No:</strong> {inv.number}
          </p>
          <p>
            <strong>Date:</strong> {inv.issueDate}
          </p>
          <p>
            <strong>Place of supply:</strong> {inv.placeOfSupplyName || "—"} ({inv.placeOfSupplyStateCode || "—"})
          </p>
        </div>
        <div>
          <p>
            <strong>Tax mode:</strong> {taxModeLabel(inv.taxMode)}
          </p>
          <p>
            <strong>Reverse charge:</strong> {inv.reverseCharge ? "Yes" : "No"}
          </p>
          <p>
            <strong>Status:</strong> {inv.status}
          </p>
        </div>
      </div>

      <div className={styles.tableWrap} style={{ marginTop: "0.85rem" }}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Description</th>
              <th>HSN/SAC</th>
              <th>UOM</th>
              <th className={styles.num}>Qty</th>
              <th className={styles.num}>Rate</th>
              <th className={styles.num}>Disc</th>
              <th className={styles.num}>Taxable</th>
              <th className={styles.num}>Tax%</th>
              <th className={styles.num}>CGST</th>
              <th className={styles.num}>SGST</th>
              <th className={styles.num}>IGST</th>
              <th className={styles.num}>Total</th>
            </tr>
          </thead>
          <tbody>
            {items.map((it) => {
              const itemTaxable = resolveTaxablePaise(it.taxableValuePaise, it.lineSubtotalPaise);
              return (
                <tr key={it.id}>
                  <td>{it.description}</td>
                  <td>{it.hsnSac || "—"}</td>
                  <td>{it.uom || "—"}</td>
                  <td className={styles.num}>{it.quantity}</td>
                  <td className={styles.num}>{formatINR(it.unitPricePaise)}</td>
                  <td className={styles.num}>{formatINR(it.discountPaise ?? 0)}</td>
                  <td className={styles.num}>{formatINR(itemTaxable)}</td>
                  <td className={styles.num}>{((it.taxRateBps ?? 0) / 100).toFixed(2)}%</td>
                  <td className={styles.num}>{formatINR(it.cgstPaise ?? 0)}</td>
                  <td className={styles.num}>{formatINR(it.sgstPaise ?? 0)}</td>
                  <td className={styles.num}>{formatINR(it.igstPaise ?? 0)}</td>
                  <td className={styles.num}>
                    <strong>{formatINR(it.lineTotalPaise)}</strong>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <dl className={styles.sheetTotals}>
        <div>
          <dt>Subtotal</dt>
          <dd>{formatINR(inv.subtotalPaise)}</dd>
        </div>
        <div>
          <dt>Total discount</dt>
          <dd>- {formatINR(totalDiscountPaise)}</dd>
        </div>
        <div>
          <dt>Taxable value</dt>
          <dd>{formatINR(totalTaxablePaise)}</dd>
        </div>
        <div>
          <dt>CGST / SGST / IGST</dt>
          <dd>
            {formatINR(inv.cgstPaise ?? 0)} / {formatINR(inv.sgstPaise ?? 0)} / {formatINR(inv.igstPaise ?? 0)}
          </dd>
        </div>
        <div className={styles.sheetGrandTotal}>
          <dt>Grand total</dt>
          <dd>{formatINR(inv.totalPaise)}</dd>
        </div>
      </dl>

      {inv.notes ? <p className={styles.note}>Notes: {inv.notes}</p> : null}
    </div>
  );
}
