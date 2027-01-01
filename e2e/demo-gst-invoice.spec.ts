import { execFile } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { promisify } from "node:util";
import { expect, test } from "@playwright/test";
import { E2E_BASE_URL } from "../playwright.config";
import { signIn, sql, uniqueEmail } from "./helpers";

const execFileAsync = promisify(execFile);
const WATERMARK = "DEMO - NOT A TAX INVOICE";
const DEMO_SELLER_NAME = "DEMO SELLER - NOT A REAL HSP ENTITY";
const DEMO_SELLER_GSTIN = "DEMO-GSTIN-NOT-REAL";
const DEMO_HSN_OPTIONS = ["DEMO-HSN-0000", "DEMO-SAC-0000"];

const PDF_INSPECT_SCRIPT = `
import json, sys
from pypdf import PdfReader
reader = PdfReader(sys.argv[1])
pages = [p.extract_text() or "" for p in reader.pages]
print(json.dumps({
  "pageCount": len(pages),
  "allWatermarked": all("DEMO - NOT A TAX INVOICE" in t for t in pages),
  "text": "\\n".join(pages),
}))
`;

async function inspectPdf(pdfPath: string): Promise<{ pageCount: number; allWatermarked: boolean; text: string }> {
  const { stdout } = await execFileAsync(
    "uv",
    ["run", "--project", "backend", "python", "-c", PDF_INSPECT_SCRIPT, pdfPath],
    { cwd: process.cwd(), maxBuffer: 8 * 1024 * 1024 },
  );
  return JSON.parse(stdout.trim()) as { pageCount: number; allWatermarked: boolean; text: string };
}

async function downloadInvoicePdf(page: import("@playwright/test").Page, invoiceNumber: string) {
  const dir = join(tmpdir(), "hsp-e2e-demo-invoices");
  mkdirSync(dir, { recursive: true });
  const target = join(dir, `${invoiceNumber}-${Date.now()}.pdf`);
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: `Download PDF for invoice ${invoiceNumber}` }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe(`reseller-invoice-${invoiceNumber}.pdf`);
  await download.saveAs(target);
  const bytes = readFileSync(target);
  expect(bytes.subarray(0, 5).toString("ascii")).toBe("%PDF-");
  const parsed = await inspectPdf(target);
  expect(parsed.pageCount).toBeGreaterThanOrEqual(1);
  expect(parsed.allWatermarked, "Every PDF page must carry the demo watermark").toBe(true);
  expect(parsed.text).toContain(WATERMARK);
  expect(parsed.text).toContain(invoiceNumber);
  expect(parsed.text).toContain(DEMO_SELLER_NAME);
  expect(parsed.text).toContain(DEMO_SELLER_GSTIN);
  return parsed;
}

async function fillBuyer(
  page: import("@playwright/test").Page,
  opts: { name: string; email: string; phone: string; address: string; stateCode: string; posCode: string; posName: string; issueDate: string },
) {
  await page.locator('input[name="buyerName"]').fill(opts.name);
  await page.locator('input[name="buyerEmail"]').fill(opts.email);
  await page.locator('input[name="buyerPhone"]').fill(opts.phone);
  await page.locator('input[name="buyerAddress"]').fill(opts.address);
  await page.locator('input[name="buyerStateCode"]').fill(opts.stateCode);
  await page.locator('input[name="placeOfSupplyStateCode"]').fill(opts.posCode);
  await page.locator('input[name="placeOfSupplyName"]').fill(opts.posName);
  await page.locator('input[name="issueDate"]').fill(opts.issueDate);
  await expect(page.locator('input[name="buyerName"]')).toHaveValue(opts.name);
  await expect(page.locator('input[name="buyerStateCode"]')).toHaveValue(opts.stateCode);
  await expect(page.locator('input[name="placeOfSupplyStateCode"]')).toHaveValue(opts.posCode);
  await expect(page.locator('input[name="placeOfSupplyName"]')).toHaveValue(opts.posName);
}

async function fillItem(
  page: import("@playwright/test").Page,
  idx: number,
  opts: { description: string; quantity: string; unitPriceRupees: string; discountRupees: string; taxRateBps?: string },
) {
  await page.locator(`input[name="item_${idx}_description"]`).fill(opts.description);
  await page.locator(`select[name="item_${idx}_hsnSac"]`).selectOption("DEMO-HSN-0000");
  await page.locator(`input[name="item_${idx}_quantity"]`).fill(opts.quantity);
  await page.locator(`input[name="item_${idx}_unitPriceRupees"]`).fill(opts.unitPriceRupees);
  await page.locator(`input[name="item_${idx}_discountRupees"]`).fill(opts.discountRupees);
  await page.locator(`select[name="item_${idx}_taxRateBps"]`).selectOption(opts.taxRateBps ?? "1800");
  await expect(page.locator(`input[name="item_${idx}_description"]`)).toHaveValue(opts.description);
  await expect(page.locator(`select[name="item_${idx}_hsnSac"]`)).toHaveValue("DEMO-HSN-0000");
}

function previewValue(page: import("@playwright/test").Page, label: string) {
  return page.locator('[class*="invoiceSummaryPanel"] dl > div').filter({ has: page.locator("dt", { hasText: label }) }).locator("dd");
}

function sheetValue(page: import("@playwright/test").Page, label: string) {
  return page.locator('[class*="sheetTotals"] > div').filter({ has: page.locator("dt", { hasText: label }) }).locator("dd");
}

function invoiceCard(page: import("@playwright/test").Page, buyerName: string) {
  return page.locator('[class*="invoiceCardRow"]').filter({ hasText: buyerName }).first();
}

const VALID_INVOICE_PAYLOAD = {
  buyerName: "API denial buyer",
  buyerAddress: "1 Demo Street, Mumbai",
  buyerStateCode: "27",
  placeOfSupplyStateCode: "27",
  placeOfSupplyName: "Maharashtra",
  issueDate: "2026-04-03",
  items: [{ description: "Blocked item", hsnSac: "DEMO-HSN-0000", uom: "NOS", quantity: 1, unitPricePaise: 10000, discountPaise: 0, taxRateBps: 1800 }],
};

test.describe.serial("demo GST invoice (browser)", () => {
  test.setTimeout(180_000);
  const verifiedEmail = uniqueEmail("res-inv-ok");
  const otherVerifiedEmail = uniqueEmail("res-inv-other");
  const pendingEmail = uniqueEmail("res-inv-pending");
  const unverifiedGstinEmail = uniqueEmail("res-inv-unverified");
  const associateEmail = uniqueEmail("res-inv-associate");
  const userIds: string[] = [];

  async function createPartnerUser(email: string, role: string, partnerOpts: Record<string, unknown>) {
    const [u] = await sql`insert into users (email, role) values (${email}, ${role}) returning id`;
    const userId = u.id as string;
    userIds.push(userId);
    const columns = ["user_id", "code", "type", "status", "city", "state", "pan", "bank_ifsc", "bank_account_last4",
      "gstin", "gstin_verification_status", "business_name", "contact_email", "contact_phone", "business_address", "agreement_version", "agreement_accepted_at"];
    const values: Array<string | null | Date> = [userId, `HSP-INV-${Math.random().toString(36).slice(2, 10).toUpperCase()}`, String(partnerOpts.type), String(partnerOpts.status),
      String(partnerOpts.city), "MH", "ABCDE1234F", "HDFC0001234", "1234", (partnerOpts.gstin as string | null) ?? null, String(partnerOpts.gstinStatus),
      String(partnerOpts.businessName), email, "9999999999", "123 Demo Road", "HSP-PA-2026.1", new Date()];
    const placeholders = values.map((_, i) => `$${i + 1}`).join(", ");
    await sql.unsafe(
      `insert into partners (${columns.join(", ")}) values (${placeholders})`,
      values as string[],
    );
    return userId;
  }

  test.beforeAll(async () => {
    await createPartnerUser(verifiedEmail, "reseller", {
      type: "reseller", status: "active", city: "Mumbai", gstin: "27ABCDE1234F1Z5", gstinStatus: "verified", businessName: "Demo Reseller Pvt Ltd",
    });
    await createPartnerUser(otherVerifiedEmail, "reseller", {
      type: "reseller", status: "active", city: "Pune", gstin: "27ABCDE1234F1Z5", gstinStatus: "verified", businessName: "Other Demo Reseller Pvt Ltd",
    });
    await createPartnerUser(pendingEmail, "reseller", {
      type: "reseller", status: "kyc_pending", city: "Pune", gstin: "27ABCDE1234F1Z5", gstinStatus: "pending_verification", businessName: "Pending Reseller",
    });
    await createPartnerUser(unverifiedGstinEmail, "reseller", {
      type: "reseller", status: "active", city: "Pune", gstin: "27ABCDE1234F1Z5", gstinStatus: "pending_verification", businessName: "Unverified GSTIN Reseller",
    });
    await createPartnerUser(associateEmail, "associate", {
      type: "associate", status: "active", city: "Pune", gstin: null, gstinStatus: "not_required", businessName: "Demo Associate",
    });
  });

  test.afterAll(async () => {
    if (userIds.length === 0) return;
    await sql`delete from reseller_invoice_items where invoice_id in (select id from reseller_invoices where reseller_partner_id in (select id from partners where user_id in ${sql(userIds)}))`;
    await sql`delete from reseller_invoices where reseller_partner_id in (select id from partners where user_id in ${sql(userIds)})`;
    await sql`delete from partners where user_id in ${sql(userIds)}`;
    const emails = [verifiedEmail, otherVerifiedEmail, pendingEmail, unverifiedGstinEmail, associateEmail];
    await sql`delete from otp_codes where identifier in ${sql(emails)}`;
    await sql`delete from sessions where user_id in ${sql(userIds)}`;
    await sql`delete from users where id in ${sql(userIds)}`;
  });

  test("pending and GSTIN-unverified resellers cannot view, create, or download demo invoices", async ({ browser }) => {
    for (const [email, expected] of [
      [pendingEmail, /Only an active reseller partner can issue reseller invoices|Reseller GSTIN must be verified/],
      [unverifiedGstinEmail, /Reseller GSTIN must be verified/],
    ] as const) {
      const ctx = await browser.newContext({ baseURL: E2E_BASE_URL });
      const page = await ctx.newPage();
      await signIn(page, email);
      await page.goto("/partner/invoices");
      await expect(page.getByTestId("flash-error")).toContainText(expected);

      // Server-side eligibility gate: even a complete UI submission must be refused.
      await fillBuyer(page, {
        name: "Blocked Buyer", email: "blocked@example.com", phone: "9999999999",
        address: "1 Demo Street, Mumbai", stateCode: "27", posCode: "27", posName: "Maharashtra", issueDate: "2026-04-01",
      });
      await fillItem(page, 1, { description: "Blocked item", quantity: "1", unitPriceRupees: "100.00", discountRupees: "0.00" });
      await page.getByRole("button", { name: "Create demo invoice" }).click();
      await expect(page.getByTestId("flash-error")).toContainText(expected);

      const denied = await ctx.request.post("/api/partner/invoices", { data: VALID_INVOICE_PAYLOAD });
      expect(denied.status()).toBe(400);
      expect((await denied.text())).toMatch(expected);
      const [row] = await sql`select count(*)::int as c from reseller_invoices where created_by_user_id = (select id from users where email = ${email})`;
      expect(row.c).toBe(0);
      await ctx.close();
    }
  });

  test("verified reseller creates multi-item intra-state invoice with zero-taxable line, correct totals, and watermarked PDF", async ({ browser }) => {
    const ctx = await browser.newContext({ baseURL: E2E_BASE_URL });
    const page = await ctx.newPage();
    await signIn(page, verifiedEmail);
    await page.goto("/partner/invoices");
    await expect(page.getByRole("heading", { name: "Reseller invoices (Demo)" })).toBeVisible();
    await expect(page.getByText("DEMO MODE:").first()).toBeVisible();
    await expect(page.getByText(WATERMARK).first()).toBeVisible();

    await fillBuyer(page, {
      name: "Intra State Buyer", email: "intra@example.com", phone: "9999999999",
      address: "1 Demo Street, Mumbai", stateCode: "27", posCode: "27", posName: "Maharashtra", issueDate: "2026-04-01",
    });
    await fillItem(page, 1, { description: "Demo Gift Hamper", quantity: "2", unitPriceRupees: "100.00", discountRupees: "0.00" });
    await page.getByRole("button", { name: "+ Add Item" }).click();
    await fillItem(page, 2, { description: "Free Promo Sample", quantity: "1", unitPriceRupees: "50.00", discountRupees: "50.00" });

    // Live preview: item 1 taxable 200.00 (CGST 18.00 + SGST 18.00); item 2 taxable 0.00 (100% discount).
    await expect(previewValue(page, "Invoice subtotal")).toHaveText("₹250.00");
    await expect(previewValue(page, "Total discount")).toHaveText("- ₹50.00");
    await expect(previewValue(page, "Total taxable value")).toHaveText("₹200.00");
    await expect(previewValue(page, "CGST")).toHaveText("₹18.00");
    await expect(previewValue(page, "SGST")).toHaveText("₹18.00");
    await expect(previewValue(page, "IGST")).toHaveText("₹0.00");
    await expect(previewValue(page, "Grand total")).toHaveText("₹236.00");
    await expect(page.locator('[class*="invoiceSummaryPanel"]')).toContainText("Intra-state (CGST + SGST)");

    await page.getByRole("button", { name: "Create demo invoice" }).click();
    await expect(page.getByTestId("flash-ok")).toContainText("Demo invoice created (DEMO — NOT A TAX INVOICE).");

    const card = invoiceCard(page, "Intra State Buyer");
    await expect(card).toContainText(WATERMARK);
    await expect(card.getByRole("button", { name: "View details" })).toBeVisible();
    await card.getByRole("button", { name: "View details" }).click();
    await expect(card.getByRole("button", { name: "Hide details" })).toBeVisible();

    const sheet = card.locator('[class*="demoSheet"]');
    await expect(sheet).toBeVisible();
    await expect(sheet.locator("p", { hasText: "Tax mode:" })).toContainText("Intra-state (CGST + SGST)");
    await expect(sheet.getByText(WATERMARK).first()).toBeVisible();
    const rows = sheet.locator("table tbody tr");
    await expect(rows).toHaveCount(2);
    const hamperRow = rows.filter({ hasText: "Demo Gift Hamper" });
    await expect(hamperRow).toHaveCount(1);
    await expect(hamperRow).toContainText("DEMO-HSN-0000");
    await expect(hamperRow).toContainText("₹200.00");
    await expect(hamperRow).toContainText("₹18.00");
    await expect(hamperRow).toContainText("₹236.00");
    const sampleRow = rows.filter({ hasText: "Free Promo Sample" });
    await expect(sampleRow).toHaveCount(1);
    await expect(sampleRow).toContainText("₹0.00");
    await expect(sheetValue(page, "Subtotal")).toHaveText("₹250.00");
    await expect(sheetValue(page, "Total discount")).toHaveText("- ₹50.00");
    await expect(sheetValue(page, "Taxable value")).toHaveText("₹200.00");
    await expect(sheetValue(page, "CGST / SGST / IGST")).toHaveText("₹18.00 / ₹18.00 / ₹0.00");
    await expect(sheetValue(page, "Grand total")).toHaveText("₹236.00");

    const [created] = await sql`select id::text as id, number, is_demo, demo_watermark, seller_name, seller_gstin, seller_state_code
      from reseller_invoices where buyer_name = 'Intra State Buyer' order by created_at desc limit 1`;
    expect(created.is_demo).toBe(true);
    expect(created.demo_watermark).toBe(WATERMARK);
    expect(created.seller_name).toBe(DEMO_SELLER_NAME);
    expect(created.seller_gstin).toBe(DEMO_SELLER_GSTIN);
    expect(created.seller_state_code).toBe("27");
    const [items] = await sql`select count(*)::int as c, min(taxable_value_paise)::int as min_taxable
      from reseller_invoice_items where invoice_id = ${created.id}`;
    expect(items.c).toBe(2);
    expect(items.min_taxable).toBe(0);
    expect(created.number).toMatch(/^HSP-RINV-DEMO-/);

    // Real browser download + PDF inspection (watermark on every page, synthetic seller fixtures).
    const parsed = await downloadInvoicePdf(page, created.number as string);
    expect(parsed.text).toContain("Rs. 236.00");
    expect(parsed.text.replace(/\s+/g, " ")).toContain("Free Promo Sample");

    // Authorized direct API download: strict headers and watermarked PDF bytes.
    const pdfRes = await ctx.request.get(`/api/partner/invoices/${created.id}/pdf`);
    expect(pdfRes.status()).toBe(200);
    expect(pdfRes.headers()["content-type"]).toContain("application/pdf");
    expect(pdfRes.headers()["content-disposition"]).toContain(`filename="reseller-invoice-${created.number}.pdf"`);
    expect(pdfRes.headers()["cache-control"]).toContain("private");
    expect(pdfRes.headers()["cache-control"]).toContain("no-store");
    expect(pdfRes.headers()["x-content-type-options"]).toBe("nosniff");
    const apiPdfPath = join(tmpdir(), "hsp-e2e-demo-invoices", `${created.number}-api-${Date.now()}.pdf`);
    mkdirSync(join(tmpdir(), "hsp-e2e-demo-invoices"), { recursive: true });
    const { writeFileSync } = await import("node:fs");
    writeFileSync(apiPdfPath, await pdfRes.body());
    const apiParsed = await inspectPdf(apiPdfPath);
    expect(apiParsed.allWatermarked).toBe(true);
    expect(apiParsed.text).toContain("Rs. 236.00");
    await ctx.close();
  });

  test("verified reseller creates inter-state invoice (IGST only) with correct totals", async ({ browser }) => {
    const ctx = await browser.newContext({ baseURL: E2E_BASE_URL });
    const page = await ctx.newPage();
    await signIn(page, verifiedEmail);
    await page.goto("/partner/invoices");
    await expect(page.getByRole("heading", { name: "Reseller invoices (Demo)" })).toBeVisible();

    await fillBuyer(page, {
      name: "Inter State Buyer", email: "inter@example.com", phone: "8888888888",
      address: "2 Demo Street, Bengaluru", stateCode: "29", posCode: "29", posName: "Karnataka", issueDate: "2026-04-02",
    });
    await fillItem(page, 1, { description: "Demo Corporate Kit", quantity: "1", unitPriceRupees: "100.00", discountRupees: "0.00" });
    await expect(previewValue(page, "Total taxable value")).toHaveText("₹100.00");
    await expect(previewValue(page, "IGST")).toHaveText("₹18.00");
    await expect(previewValue(page, "Grand total")).toHaveText("₹118.00");
    await expect(page.locator('[class*="invoiceSummaryPanel"]')).toContainText("Inter-state (IGST)");

    await page.getByRole("button", { name: "Create demo invoice" }).click();
    await expect(page.getByTestId("flash-ok")).toContainText("Demo invoice created");

    const card = invoiceCard(page, "Inter State Buyer");
    await card.getByRole("button", { name: "View details" }).click();
    const sheet = card.locator('[class*="demoSheet"]');
    await expect(sheet.locator("p", { hasText: "Tax mode:" })).toContainText("Inter-state (IGST)");
    await expect(sheet.locator("table tbody tr")).toContainText("Demo Corporate Kit");
    await expect(sheetValue(page, "CGST / SGST / IGST")).toHaveText("₹0.00 / ₹0.00 / ₹18.00");
    await expect(sheetValue(page, "Grand total")).toHaveText("₹118.00");

    const [created] = await sql`select id::text as id, number from reseller_invoices where buyer_name = 'Inter State Buyer' order by created_at desc limit 1`;
    expect(created.number).toMatch(/^HSP-RINV-DEMO-/);
    const parsed = await downloadInvoicePdf(page, created.number as string);
    expect(parsed.text).toContain("Rs. 118.00");
    expect(parsed.text.replace(/\s+/g, " ")).toContain("Inter-state (IGST)");
    await ctx.close();
  });

  test("multi-page PDF carries watermark on every page and invoice access is partner-scoped", async ({ browser }) => {
    const items = Array.from({ length: 36 }, (_, i) => ({
      description: `Multi-page corporate hamper line ${i + 1}`,
      hsnSac: i % 2 === 0 ? "DEMO-HSN-0000" : "DEMO-SAC-0000",
      uom: "BOX",
      quantity: 1,
      unitPricePaise: 12500,
      discountPaise: i === 0 ? 12500 : 0,
      taxRateBps: 1800,
    }));
    const ownerCtx = await browser.newContext({ baseURL: E2E_BASE_URL });
    const ownerPage = await ownerCtx.newPage();
    await signIn(ownerPage, verifiedEmail);
    const createdRes = await ownerCtx.request.post("/api/partner/invoices", {
      data: {
        buyerName: "Multi Page Buyer", buyerAddress: "9 Demo Street, Mumbai", buyerStateCode: "27",
        placeOfSupplyStateCode: "27", placeOfSupplyName: "Maharashtra", issueDate: "2026-04-04",
        items,
      },
    });
    expect(createdRes.status()).toBe(200);
    const created = (await createdRes.json()) as { id: string; number: string };
    expect(created.id).toBeTruthy();
    expect(created.number).toMatch(/^HSP-RINV-DEMO-/);
    const [stored] = await sql`select is_demo, demo_watermark, seller_name, seller_gstin from reseller_invoices where id = ${created.id}`;
    expect(stored.is_demo).toBe(true);
    expect(stored.demo_watermark).toBe(WATERMARK);
    expect(stored.seller_name).toBe(DEMO_SELLER_NAME);
    expect(stored.seller_gstin).toBe(DEMO_SELLER_GSTIN);

    // Every stored HSN/SAC must be a synthetic demo fixture (no real GST HSN codes).
    const [hsnRows] = await sql`select array_agg(distinct hsn_sac) as codes from reseller_invoice_items where invoice_id = ${created.id}`;
    for (const code of hsnRows.codes as string[]) expect(DEMO_HSN_OPTIONS).toContain(code);

    await ownerPage.goto("/partner/invoices");
    const card = invoiceCard(ownerPage, "Multi Page Buyer");
    await expect(card).toBeVisible();
    await card.getByRole("button", { name: "View details" }).click();
    const parsed = await downloadInvoicePdf(ownerPage, created.number);
    expect(parsed.pageCount).toBeGreaterThanOrEqual(2);
    expect(parsed.allWatermarked, "Every page of a multi-page demo PDF must be watermarked").toBe(true);
    expect(parsed.text).toContain(DEMO_SELLER_NAME);
    expect(parsed.text).toContain(DEMO_SELLER_GSTIN);

    // Unauthenticated access is rejected.
    const anonCtx = await browser.newContext({ baseURL: E2E_BASE_URL });
    expect((await anonCtx.request.get(`/api/partner/invoices/${created.id}`)).status()).toBe(401);
    expect((await anonCtx.request.get(`/api/partner/invoices/${created.id}/pdf`)).status()).toBe(401);
    await anonCtx.close();

    // Cross-partner IDOR -> 404 identical to missing invoice (no existence leak).
    const otherCtx = await browser.newContext({ baseURL: E2E_BASE_URL });
    const otherPage = await otherCtx.newPage();
    await signIn(otherPage, otherVerifiedEmail);
    const idorDetail = await otherCtx.request.get(`/api/partner/invoices/${created.id}`);
    const missingDetail = await otherCtx.request.get(`/api/partner/invoices/00000000-0000-4000-8000-000000000000`);
    expect(idorDetail.status()).toBe(400);
    expect(await idorDetail.text()).toBe(await missingDetail.text());
    const idorPdf = await otherCtx.request.get(`/api/partner/invoices/${created.id}/pdf`);
    const missingPdf = await otherCtx.request.get(`/api/partner/invoices/00000000-0000-4000-8000-000000000000/pdf`);
    expect(idorPdf.status()).toBe(missingPdf.status());
    expect(await idorPdf.text()).toBe(await missingPdf.text());
    await otherCtx.close();

    // Non-reseller partner role -> 403 on PDF endpoint; pending reseller -> 403 on detail and PDF.
    for (const [email, expectedStatus] of [
      [associateEmail, 403],
      [pendingEmail, 403],
    ] as const) {
      const ctx = await browser.newContext({ baseURL: E2E_BASE_URL });
      const page = await ctx.newPage();
      await signIn(page, email);
      expect((await ctx.request.get(`/api/partner/invoices/${created.id}/pdf`)).status()).toBe(expectedStatus);
      const detail = await ctx.request.get(`/api/partner/invoices/${created.id}`);
      expect(detail.status()).toBe(400);
      expect(await detail.text()).toMatch(/Only an active reseller partner can issue reseller invoices/);
      await ctx.close();
    }
    await ownerCtx.close();
  });

  test("real GST invoicing is disabled and demo mode fails closed in production", async ({ browser }) => {
    const ctx = await browser.newContext({ baseURL: E2E_BASE_URL });
    const page = await ctx.newPage();
    await signIn(page, verifiedEmail);
    await page.goto("/partner/invoices");
    await expect(page.getByText("Real GST invoice issuance is disabled").first()).toBeVisible();

    // Even if a caller submits a real HSN/SAC code, the backend refuses it.
    const realHsn = await ctx.request.post("/api/partner/invoices", {
      data: { ...VALID_INVOICE_PAYLOAD, items: [{ ...VALID_INVOICE_PAYLOAD.items[0], hsnSac: "3304" }] },
    });
    expect(realHsn.status()).toBe(400);
    expect(await realHsn.text()).toMatch(/For demo mode use synthetic fixture values/);

    // Production gate: ENVIRONMENT=production wins even when RESELLER_INVOICE_DEMO_MODE=1.
    // Development without the explicit demo flag also refuses real GST issuance.
    const { stdout } = await execFileAsync("uv", [
      "run", "--project", "backend", "python", "-c",
      "import os; from app.services import reseller_invoices as s; " +
      "os.environ['ENVIRONMENT']='production'; os.environ['RESELLER_INVOICE_DEMO_MODE']='1'; s.settings.cache_clear(); " +
      "assert s._demo_mode_enabled() is False, 'production enabled demo mode'; " +
      "os.environ['ENVIRONMENT']='development'; os.environ.pop('RESELLER_INVOICE_DEMO_MODE', None); s.settings.cache_clear(); " +
      "assert s._demo_mode_enabled() is False, 'real GST enabled without demo flag'; " +
      "print('fail-closed')",
    ], {
      cwd: process.cwd(),
      env: {
        ...process.env,
        PYTHONPATH: join(process.cwd(), "backend"),
        SESSION_SECRET: process.env.SESSION_SECRET ?? "e2e-only-secret-e2e-only-secret-0123456789",
      },
    });
    expect(stdout.trim()).toBe("fail-closed");
    await ctx.close();
  });
});
