import test from "node:test";
import assert from "node:assert/strict";
import { formatINR } from "../../../../lib/commerce/pricing";
import {
  computeInvoicePreview,
  parseDownloadFilename,
  parseRupeesToPaise,
  parseStrictPaiseString,
  resolveInvoiceDiscountPaise,
  resolveTaxablePaise,
  validateBuyerGstinAndState,
  type DraftLineItem,
} from "../invoiceMath";

test("zero-taxable-value regression: preserves 0, formats 10000, falls back on null/undefined", () => {
  assert.equal(resolveTaxablePaise(0, 10000), 0);
  assert.equal(formatINR(resolveTaxablePaise(0, 10000)), "₹0.00");

  assert.equal(resolveTaxablePaise(10000, 5000), 10000);
  assert.equal(formatINR(resolveTaxablePaise(10000, 5000)), "₹100.00");

  assert.equal(resolveTaxablePaise(null, 25000), 25000);
  assert.equal(resolveTaxablePaise(undefined, 25000), 25000);
});

test("parseRupeesToPaise converts integer paise cleanly and rejects fractional paise & negatives", () => {
  assert.deepEqual(parseRupeesToPaise("100"), { ok: true, paise: 10000 });
  assert.deepEqual(parseRupeesToPaise("100.5"), { ok: true, paise: 10050 });
  assert.deepEqual(parseRupeesToPaise("100.50"), { ok: true, paise: 10050 });
  assert.deepEqual(parseRupeesToPaise("0.00"), { ok: true, paise: 0 });
  assert.deepEqual(parseRupeesToPaise(""), { ok: true, paise: 0 });

  const frac = parseRupeesToPaise("10.125", "Unit price");
  assert.equal(frac.ok, false);
  if (!frac.ok) assert.match(frac.error, /2 decimal places/i);

  const neg = parseRupeesToPaise("-5", "Discount");
  assert.equal(neg.ok, false);

  const bad = parseRupeesToPaise("abc", "Unit price");
  assert.equal(bad.ok, false);

  assert.deepEqual(parseStrictPaiseString("10050"), { ok: true, paise: 10050 });
  assert.equal(parseStrictPaiseString("100.5").ok, false);
});

test("validateBuyerGstinAndState matches 6-row GSTIN/state matrix", () => {
  assert.equal(validateBuyerGstinAndState("33ABCDE1234F1Z5", "33"), null);
  assert.equal(validateBuyerGstinAndState("29ABCDE1234F1Z5", "29"), null);
  assert.notEqual(validateBuyerGstinAndState("29ABCDE1234F1Z5", "33"), null);
  assert.notEqual(validateBuyerGstinAndState("00ABCDE1234F1Z5", "00"), null);
  assert.notEqual(validateBuyerGstinAndState("39ABCDE1234F1Z5", "39"), null);
  assert.equal(validateBuyerGstinAndState("", "33"), null);
});

test("computeInvoicePreview reconciles 10+ multi-item lines, discounts, zero-taxable line, and intra/inter tax", () => {
  const draftLines: DraftLineItem[] = [
    {
      id: "line-free",
      description: "Fully discounted promo item",
      hsnSac: "DEMO-HSN-0000",
      uom: "NOS",
      quantity: "1",
      unitPriceRupees: "50.00",
      discountRupees: "50.00",
      taxRateBps: 1800,
    },
    ...Array.from({ length: 10 }, (_, idx): DraftLineItem => ({
      id: `line-${idx + 1}`,
      description: `Hamper Item ${idx + 1}`,
      hsnSac: idx % 2 === 0 ? "DEMO-HSN-0000" : "DEMO-SAC-0000",
      uom: "BOX",
      quantity: "2",
      unitPriceRupees: "100.00",
      discountRupees: "10.00",
      taxRateBps: 1800,
    })),
  ];

  // Intra-state (demo seller 27 -> POS 27)
  const intra = computeInvoicePreview(draftLines, "27");
  assert.equal(intra.hasErrors, false);
  assert.equal(intra.taxMode, "intra_cgst_sgst");
  assert.equal(intra.lines[0].taxablePaise, 0);
  assert.equal(intra.subtotalPaise, 5000 + 10 * 20000);
  assert.equal(intra.discountPaise, 5000 + 10 * 1000);
  assert.equal(intra.taxablePaise, 10 * 19000);
  assert.equal(intra.igstPaise, 0);
  assert.equal(intra.cgstPaise + intra.sgstPaise, intra.taxPaise);
  assert.equal(intra.grandTotalPaise, intra.taxablePaise + intra.taxPaise);

  // Inter-state (demo seller 27 -> POS 29)
  const inter = computeInvoicePreview(draftLines, "29");
  assert.equal(inter.taxMode, "inter_igst");
  assert.equal(inter.cgstPaise, 0);
  assert.equal(inter.sgstPaise, 0);
  assert.equal(inter.igstPaise, inter.taxPaise);
  assert.equal(inter.grandTotalPaise, inter.taxablePaise + inter.taxPaise);
});

test("computeInvoicePreview rejects discount exceeding gross and unsupported GST rates", () => {
  const overDisc = computeInvoicePreview(
    [
      {
        id: "l1",
        description: "Item",
        hsnSac: "DEMO-HSN-0000",
        uom: "NOS",
        quantity: "1",
        unitPriceRupees: "100.00",
        discountRupees: "150.00",
        taxRateBps: 1800,
      },
    ],
    "27",
  );
  assert.equal(overDisc.hasErrors, true);
  assert.match(overDisc.lines[0].error || "", /exceed/i);

  const badRate = computeInvoicePreview(
    [
      {
        id: "l2",
        description: "Item",
        hsnSac: "DEMO-HSN-0000",
        uom: "NOS",
        quantity: "1",
        unitPriceRupees: "100.00",
        discountRupees: "0.00",
        taxRateBps: 1500,
      },
    ],
    "27",
  );
  assert.equal(badRate.hasErrors, true);
  assert.match(badRate.lines[0].error || "", /GST rate/i);
});

test("resolveInvoiceDiscountPaise and parseDownloadFilename behave safely", () => {
  assert.equal(resolveInvoiceDiscountPaise(2500, [{ discountPaise: 1000 }]), 2500);
  assert.equal(resolveInvoiceDiscountPaise(null, [{ discountPaise: 1000 }, { discountPaise: 500 }]), 1500);
  assert.equal(
    parseDownloadFilename('attachment; filename="reseller-invoice-HSP-RINV-DEMO-2026-AB12.pdf"'),
    "reseller-invoice-HSP-RINV-DEMO-2026-AB12.pdf",
  );
  assert.equal(parseDownloadFilename(null, "../bad/name"), "reseller-invoice-badname.pdf");
});
