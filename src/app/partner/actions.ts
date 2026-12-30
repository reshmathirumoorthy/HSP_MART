"use server";

import { redirect } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { requireRole, requireUser } from "@/lib/auth/dal";
import { PARTNER_ROLES, type Role } from "@/lib/auth/token";
import { runAndRedirect, str } from "@/lib/actionResult";

export async function applyAction(form: FormData) {
  await requireUser("/join");
  await runAndRedirect(
    "/join",
    () =>
      api.post("/partner/apply", {
        type: ["associate", "franchise", "reseller"].includes(str(form, "type")) ? str(form, "type") : "associate",
        applicantKind: str(form, "applicantKind") === "business" ? "business" : "individual",
        businessName: str(form, "businessName"),
        contactEmail: str(form, "contactEmail"),
        contactPhone: str(form, "contactPhone"),
        businessAddress: str(form, "businessAddress"),
        city: str(form, "city"),
        state: str(form, "state"),
        pan: str(form, "pan"),
        ifsc: str(form, "ifsc"),
        accountLast4: str(form, "accountLast4"),
        gstin: str(form, "gstin"),
        acceptAgreement: form.get("agree") === "on",
      }),
    "Application received.",
  );
}

export async function registerLeadAction(form: FormData) {
  await requireRole(PARTNER_ROLES);
  await runAndRedirect(
    "/partner/leads",
    () =>
      api.post("/partner/leads", {
        name: str(form, "name"),
        email: str(form, "email"),
        kind: str(form, "kind") === "individual" ? "individual" : "organisation",
        source: str(form, "source"),
      }),
    "Lead registered — protected for 90 days",
  );
}

export async function partnerQuoteAction(form: FormData) {
  await requireRole(PARTNER_ROLES);
  let number: string;
  try {
    number = (await api.post<{ number: string }>("/partner/quotes", { customerId: str(form, "customerId"), lines: str(form, "lines") })).number;
  } catch (e) {
    if (e instanceof ApiError) redirect(`/partner/quotes?error=${encodeURIComponent(e.message)}`);
    throw e;
  }
  redirect(`/partner/quotes?ok=${encodeURIComponent(`Quote ${number} created`)}`);
}

export async function partnerSendQuoteAction(number: string) {
  await requireRole(PARTNER_ROLES);
  await runAndRedirect("/partner/quotes", () => api.post(`/partner/quotes/${number}/send`), `Quote ${number} sent`);
}

export async function partnerGrievanceAction(form: FormData) {
  await requireRole(PARTNER_ROLES, "/partner/complaints");
  const order = str(form, "order");
  await runAndRedirect(
    "/partner/complaints",
    () => api.post(`/my/orders/${encodeURIComponent(order)}/grievances`, { category: str(form, "category"), description: str(form, "description") }),
    "Complaint logged — HSP will resolve it within 3 days",
  );
}

const ONBOARDING_PATH = "/partner/onboarding";
const FRANCHISE_ONBOARDING_PATH = "/franchise/onboarding";
const ONBOARDING_RETURN_PATHS = new Set([ONBOARDING_PATH, FRANCHISE_ONBOARDING_PATH]);
const FRANCHISE_ROLES: Role[] = ["franchise"];

/** Allowlisted return path so onboarding actions can serve both portals without accepting arbitrary redirects. */
function onboardingReturnPath(form: FormData): string {
  const value = str(form, "returnTo");
  return ONBOARDING_RETURN_PATHS.has(value) ? value : ONBOARDING_PATH;
}
const ONBOARDING_PROFILE_FIELDS = [
  "businessName",
  "contactName",
  "contactEmail",
  "contactPhone",
  "businessAddress",
  "city",
  "state",
  "businessDistrict",
  "businessPostalCode",
] as const;

function onboardingProfilePayload(form: FormData): Record<string, string> {
  const payload: Record<string, string> = {};
  for (const field of ONBOARDING_PROFILE_FIELDS) {
    const value = str(form, field);
    if (!value) throw new ApiError(400, "Fill in all required business profile fields.");
    payload[field] = value;
  }
  return payload;
}

export async function onboardingProfileAction(form: FormData) {
  const path = onboardingReturnPath(form);
  await requireRole(FRANCHISE_ROLES, path);
  await runAndRedirect(
    path,
    () => api.post("/partner/onboarding/profile", onboardingProfilePayload(form)),
    "Business profile saved.",
  );
}

export async function onboardingAgreementAction(form: FormData) {
  const path = onboardingReturnPath(form);
  await requireRole(FRANCHISE_ROLES, path);
  await runAndRedirect(
    path,
    () => api.post("/partner/onboarding/agreement"),
    "Current franchise agreement accepted.",
  );
}

export async function onboardingDocumentAction(form: FormData) {
  const path = onboardingReturnPath(form);
  await requireRole(FRANCHISE_ROLES, path);
  await runAndRedirect(
    path,
    () => {
      const documentType = str(form, "documentType");
      const file = form.get("file");
      if (!documentType) throw new ApiError(400, "Choose a document type.");
      if (!(file instanceof File) || file.size === 0) throw new ApiError(400, "Choose a file to upload.");
      if (file.size > 10 * 1024 * 1024) throw new ApiError(400, "Files must be 10 MB or smaller.");
      const body = new FormData();
      body.set("documentType", documentType);
      body.set("file", file, file.name);
      return api.post("/partner/onboarding/documents", body);
    },
    "Document uploaded securely.",
  );
}

const ALLOWED_GST_RATES_BPS = new Set([0, 500, 1200, 1800, 2800]);

function parsePaise(v: string, label: string): number {
  const trimmed = String(v || "").trim();
  if (!trimmed) return 0;
  if (!/^\d+$/.test(trimmed)) {
    throw new ApiError(400, `${label} must be a non-negative whole paise amount.`);
  }
  const n = Number(trimmed);
  if (!Number.isSafeInteger(n) || n < 0) {
    throw new ApiError(400, `${label} must be a non-negative whole paise amount.`);
  }
  return n;
}

export async function createResellerInvoiceAction(form: FormData) {
  await requireRole(["reseller"], "/partner/invoices");
  await runAndRedirect(
    "/partner/invoices",
    () => {
      const items: Array<Record<string, unknown>> = [];
      for (let i = 1; i <= 25; i++) {
        const description = str(form, `item_${i}_description`);
        const qtyRaw = str(form, `item_${i}_quantity`);
        const priceRaw = str(form, `item_${i}_unitPricePaise`);
        const taxRaw = str(form, `item_${i}_taxRateBps`);
        const hsnSac = str(form, `item_${i}_hsnSac`);
        const uom = str(form, `item_${i}_uom`) || "NOS";
        const discountRaw = str(form, `item_${i}_discountPaise`);
        if (!description && !qtyRaw && !priceRaw && !taxRaw && !hsnSac) continue;
        if (!description) throw new ApiError(400, `Line item ${i}: description is required.`);
        if (!/^\d+$/.test(qtyRaw)) {
          throw new ApiError(400, `Line item ${i}: quantity must be a positive whole number.`);
        }
        const quantity = Number(qtyRaw);
        if (!Number.isSafeInteger(quantity) || quantity < 1 || quantity > 100000) {
          throw new ApiError(400, `Line item ${i}: quantity must be between 1 and 100,000.`);
        }
        const unitPricePaise = parsePaise(priceRaw, `Line item ${i}: unit price`);
        const discountPaise = parsePaise(discountRaw, `Line item ${i}: discount`);
        const gross = quantity * unitPricePaise;
        if (discountPaise > gross) {
          throw new ApiError(400, `Line item ${i}: discount cannot exceed line gross value.`);
        }
        const taxRateBps = taxRaw ? Number(taxRaw) : 0;
        if (!Number.isInteger(taxRateBps) || !ALLOWED_GST_RATES_BPS.has(taxRateBps)) {
          throw new ApiError(400, `Line item ${i}: choose a supported GST rate (0%, 5%, 12%, 18%, or 28%).`);
        }
        items.push({
          description,
          hsnSac,
          uom,
          quantity,
          unitPricePaise,
          discountPaise,
          taxRateBps,
        });
      }
      if (items.length === 0) throw new ApiError(400, "Add at least one invoice line item.");
      return api.post("/partner/invoices", {
        buyerName: str(form, "buyerName"),
        buyerEmail: str(form, "buyerEmail"),
        buyerPhone: str(form, "buyerPhone"),
        buyerAddress: str(form, "buyerAddress"),
        buyerGstin: str(form, "buyerGstin"),
        buyerStateCode: str(form, "buyerStateCode"),
        placeOfSupplyStateCode: str(form, "placeOfSupplyStateCode"),
        placeOfSupplyName: str(form, "placeOfSupplyName"),
        issueDate: str(form, "issueDate"),
        notes: str(form, "notes"),
        reverseCharge: form.get("reverseCharge") === "on",
        items,
      });
    },
    "Demo invoice created (DEMO — NOT A TAX INVOICE).",
  );
}
