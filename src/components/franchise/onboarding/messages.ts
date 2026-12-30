import type { MessageKey } from "@/lib/i18n/dict";

export type Translate = (key: MessageKey) => string;

/** Minimal placeholder substitution for translated strings. */
export function formatMessage(t: Translate, key: MessageKey, vars: Record<string, string> = {}): string {
  return t(key).replace(/\{(\w+)\}/g, (_match, name: string) => vars[name] ?? "");
}

export const STATUS_KEYS: Record<string, MessageKey> = {
  applied: "status.applied",
  kyc_pending: "status.kycPending",
  active: "status.active",
  suspended: "status.suspended",
  rejected: "status.rejected",
  terminated: "status.terminated",
  not_started: "status.notStarted",
  in_progress: "status.inProgress",
  completed: "status.completed",
  inactive: "status.inactive",
};

export const STEP_KEYS: Record<string, MessageKey> = {
  profile: "franchise.onboarding.step.business",
  documents: "franchise.onboarding.step.documents",
  agreement: "franchise.onboarding.step.agreement",
  territory: "franchise.onboarding.step.territory",
  review: "franchise.onboarding.step.review",
};

export const DOCUMENT_TYPE_KEYS: Record<string, MessageKey> = {
  gst_certificate: "franchise.onboarding.document.type.gst",
  address_proof: "franchise.onboarding.document.type.address",
  bank_proof: "franchise.onboarding.document.type.bank",
};

/** Backend strings are translated by exact match in the franchise portal only. */
export const BACKEND_MESSAGE_KEYS: Record<string, MessageKey> = {
  "Fill in all required business profile fields.": "franchise.onboarding.error.requiredFields",
  "Enter a valid contact email.": "franchise.onboarding.error.invalidEmail",
  "Enter a valid contact phone number.": "franchise.onboarding.error.invalidPhone",
  "Enter a valid postal code.": "franchise.onboarding.error.invalidPostal",
  "Upload onboarding documents as a PDF, PNG or JPEG file.": "franchise.onboarding.error.fileType",
  "Files must be 10 MB or smaller.": "franchise.onboarding.error.fileSize",
  "Choose a document type.": "franchise.onboarding.error.documentType",
  "Choose a file to upload.": "franchise.onboarding.error.chooseFile",
  "Unknown onboarding document type.": "franchise.onboarding.error.unknownDocument",
  "Onboarding is already completed. Contact HSP for changes.": "franchise.onboarding.error.alreadyCompleted",
  "No franchise profile is linked to this account.": "franchise.onboarding.error.noProfile",
  "Onboarding applies to franchise partners only.": "franchise.onboarding.error.notFranchise",
  "The franchise must be approved and active before onboarding.": "franchise.onboarding.error.notActive",
  "KYC verification is pending.": "franchise.onboarding.error.kycPending",
  "Rejected franchises cannot complete onboarding.": "franchise.onboarding.error.rejected",
  "Suspended franchises cannot complete onboarding.": "franchise.onboarding.error.suspended",
  "Terminated franchises cannot complete onboarding.": "franchise.onboarding.error.terminated",
};

export const FLASH_MESSAGE_KEYS: Record<string, MessageKey> = {
  "Business profile saved.": "franchise.onboarding.flash.saved",
  "Current franchise agreement accepted.": "franchise.onboarding.flash.agreement",
  "Document uploaded securely.": "franchise.onboarding.flash.document",
};

/** Backend requirement strings are mapped to translated copy; unknown values fall back safely. */
export const REQUIREMENT_MESSAGE_KEYS: Record<string, MessageKey> = {
  "Business name": "franchise.onboarding.requirement.businessName",
  "Business name is required.": "franchise.onboarding.requirement.businessName",
  "Contact person": "franchise.onboarding.requirement.contactName",
  "Contact person is required.": "franchise.onboarding.requirement.contactName",
  "Contact email": "franchise.onboarding.requirement.contactEmail",
  "Contact email is required.": "franchise.onboarding.requirement.contactEmail",
  "Contact phone": "franchise.onboarding.requirement.contactPhone",
  "Contact phone is required.": "franchise.onboarding.requirement.contactPhone",
  "Business address": "franchise.onboarding.requirement.businessAddress",
  "Business address is required.": "franchise.onboarding.requirement.businessAddress",
  "City or service area": "franchise.onboarding.requirement.city",
  "City or service area is required.": "franchise.onboarding.requirement.city",
  State: "franchise.onboarding.requirement.state",
  "State is required.": "franchise.onboarding.requirement.state",
  District: "franchise.onboarding.requirement.businessDistrict",
  "District is required.": "franchise.onboarding.requirement.businessDistrict",
  "Postal code": "franchise.onboarding.requirement.businessPostalCode",
  "Postal code is required.": "franchise.onboarding.requirement.businessPostalCode",
  "GST certificate": "franchise.onboarding.requirement.gstCertificate",
  "GST certificate is required.": "franchise.onboarding.requirement.gstCertificate",
  "Business address proof": "franchise.onboarding.requirement.addressProof",
  "Business address proof is required.": "franchise.onboarding.requirement.addressProof",
  "Bank account proof": "franchise.onboarding.requirement.bankProof",
  "Bank account proof is required.": "franchise.onboarding.requirement.bankProof",
  "At least one active assigned territory is required.": "franchise.onboarding.requirement.territory",
  "Pending HSP review.": "franchise.onboarding.requirement.review",
  "Complete all earlier steps.": "franchise.onboarding.requirement.completeEarlier",
  "Franchise is not eligible for onboarding.": "franchise.onboarding.requirement.notEligible",
};

export function translateMessage(
  t: Translate,
  value: string | null | undefined,
  map: Record<string, MessageKey> = BACKEND_MESSAGE_KEYS,
  fallback: MessageKey = "franchise.onboarding.error.unavailable",
): string {
  if (!value) return "";
  const key = map[value];
  return key ? t(key) : t(fallback);
}

export function requirementLabel(
  t: Translate,
  value: string | null | undefined,
  agreementVersion: string,
): string {
  if (!value) return "";
  if (value.startsWith("Accept the current agreement version")) {
    return formatMessage(t, "franchise.onboarding.requirement.agreement", { version: agreementVersion });
  }
  const key = REQUIREMENT_MESSAGE_KEYS[value];
  return key ? t(key) : translateMessage(t, value);
}

export function statusLabel(t: Translate, value: string | null | undefined): string {
  if (!value) return t("franchise.onboarding.notAvailable");
  const key = STATUS_KEYS[value];
  return key ? t(key) : t("franchise.onboarding.notAvailable");
}

export function stepLabel(t: Translate, value: string): string {
  const key = STEP_KEYS[value];
  return key ? t(key) : t("franchise.onboarding.notAvailable");
}

export function documentTypeLabel(t: Translate, value: string): string {
  const key = DOCUMENT_TYPE_KEYS[value];
  return key ? t(key) : t("franchise.onboarding.document.type.unknown");
}
