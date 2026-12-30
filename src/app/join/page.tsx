import type { Metadata } from "next";
import Link from "next/link";
import { requireUser } from "@/lib/auth/dal";
import { btnCls, Card, Flash, inputCls } from "@/components/portal/ui";
import { PageHero } from "@/components/internal/EditorialPage";
import { api } from "@/lib/api";
import { applyAction } from "../partner/actions";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "./join.module.css";

export const metadata: Metadata = { title: "Become an HSP partner" };

type PartnerMe = {
  code: string;
  type: "associate" | "franchise" | "enterprise" | "reseller";
  status: string;
  gstin?: string | null;
  gstinVerificationStatus?: string | null;
  gstinVerificationNote?: string | null;
  kycVerifiedAt?: string | null;
  rejectionReason?: string | null;
};

function partnerCategoryLabel(type: PartnerMe["type"]) {
  if (type === "reseller") return "Reseller Partner";
  if (type === "franchise") return "Franchise Partner";
  if (type === "enterprise") return "Enterprise Partner";
  return "Referral Partner";
}

function gstinStatusLabel(partner: PartnerMe) {
  if (partner.type !== "reseller") return partner.gstin ? "GSTIN on file (optional)." : "GSTIN optional for referral partners.";
  const status = partner.gstinVerificationStatus || (partner.gstin ? "pending_verification" : "missing");
  if (status === "verified") return "GSTIN verified.";
  if (status === "rejected") return `GSTIN verification rejected${partner.gstinVerificationNote ? `: ${partner.gstinVerificationNote}` : "."}`;
  if (status === "pending_verification") return "GSTIN verification pending. Reseller eligibility is granted only after GSTIN is verified.";
  return "GSTIN is required for reseller eligibility. Add a valid GSTIN and complete verification.";
}

export default async function JoinPage({ searchParams }: { searchParams: Promise<{ error?: string; ok?: string }> }) {
  await loadSiteData();
  await requireUser("/join");
  const flash = await searchParams;
  let partner: PartnerMe | null = null;
  let AGREEMENT_VERSION = "HSP-PA-2026.1";
  let loadError: string | null = null;
  try {
    const me = await api.get<{ partner: PartnerMe | null; agreementVersion: string }>("/partner/me");
    partner = me.partner;
    AGREEMENT_VERSION = me.agreementVersion;
  } catch {
    loadError = "We could not load your partner application status right now. Please refresh to try again.";
  }

  const isFranchise = partner?.type === "franchise";
  const isApprovedFranchise = isFranchise && partner?.status === "active";
  const isApprovedPartner = partner?.status === "active";
  const statusLabel =
    partner == null
      ? null
      : partner.status === "active"
        ? "Approved"
        : partner.status === "rejected"
          ? "Needs attention"
          : partner.status === "suspended"
            ? "Suspended"
            : partner.status === "terminated"
              ? "Terminated"
              : "Application received";
  const kycLabel =
    partner == null
      ? null
      : partner.kycVerifiedAt || ["active", "suspended", "terminated"].includes(partner.status)
        ? "KYC verified"
        : partner.status === "rejected"
          ? "KYC needs attention"
          : "KYC pending verification";

  return (
    <main className={styles.page}>
      <PageHero
        eyebrow="Partner program"
        title="Become an HSP partner"
        lead="Choose the partner category that matches your business. Referral partners earn commission on genuine referred customer purchases. Reseller partners buy at applicable reseller pricing and invoice their end customer."
      />
      <div className={styles.body}>
        <div className={styles.categoryGrid}>
          <section className={styles.categoryCard}>
            <p className={styles.categoryTitle}>Referral Partner</p>
            <p className={styles.categoryCopy}>
              For individuals or business entities. GSTIN is optional. HSP invoices the customer and pays eligible
              referral commission on successful genuine referred purchases. Your own purchases do not earn referral
              commission.
            </p>
          </section>
          <section className={styles.categoryCard}>
            <p className={styles.categoryTitle}>Reseller Partner</p>
            <p className={styles.categoryCopy}>
              GSTIN is mandatory and must be verified before reseller eligibility is granted. Reseller margin applies
              under the approved reseller policy; you invoice the end customer. Your own purchases do not earn referral
              commission.
            </p>
          </section>
        </div>

        <Flash error={flash.error || loadError || undefined} />
        {partner ? (
          <div className={styles.statusWrap}>
            <Card>
              <p data-testid="application-status" className={styles.statusValue}>
                {partnerCategoryLabel(partner.type)} application {partner.code}: <strong>{statusLabel}</strong>
              </p>
              <p className={styles.statusMeta} data-testid="application-kyc-status">
                {kycLabel}. {gstinStatusLabel(partner)}
                {partner.status === "active" && isFranchise
                  ? " Your franchise account is approved. You can access your franchise dashboard."
                  : partner.status === "active"
                    ? " Your partner account is active."
                    : partner.status === "rejected"
                      ? partner.rejectionReason
                        ? ` ${partner.rejectionReason}`
                        : " Please contact HSP support for next steps."
                      : partner.status === "suspended"
                        ? " Your account is currently suspended. Please contact HSP support for next steps."
                        : partner.status === "terminated"
                          ? " Your account has been terminated. Please contact HSP support if you need assistance."
                          : " HSP will review your application, KYC, and any required GST verification before activation."}
              </p>
              {isApprovedFranchise ? (
                <div className={styles.statusActions}>
                  <Link
                    href="/franchise/dashboard"
                    className={btnCls}
                    data-testid="franchise-dashboard-cta"
                  >
                    Go to Franchise Dashboard
                  </Link>
                </div>
              ) : isApprovedPartner ? (
                <div className={styles.statusActions}>
                  <Link href="/partner" className={styles.portalLink} data-testid="partner-portal-cta">
                    Open partner portal
                  </Link>
                </div>
              ) : null}
            </Card>
          </div>
        ) : loadError ? (
          <div className={styles.statusWrap}>
            <Card>
              <p className={styles.statusMeta}>
                Application status could not be loaded. The application form is hidden to avoid duplicate submissions.
              </p>
            </Card>
          </div>
        ) : (
          <form action={applyAction} data-testid="franchise-application-form">
            <div className={styles.formWrap}>
              <Card>
                <div className={styles.formGrid}>
                  <label className={`${styles.field} ${styles.fieldWide}`}>
                    Partner category
                    <select name="type" className={inputCls} suppressHydrationWarning defaultValue="associate">
                      <option value="associate">Referral Partner — GSTIN optional</option>
                      <option value="reseller">Reseller Partner — GSTIN mandatory and verification required</option>
                      <option value="franchise">City Business Franchise (existing franchise program)</option>
                    </select>
                  </label>
                  <label className={`${styles.field} ${styles.fieldWide}`}>
                    Applicant type
                    <select name="applicantKind" className={inputCls} suppressHydrationWarning defaultValue="individual">
                      <option value="individual">Individual</option>
                      <option value="business">Business entity</option>
                    </select>
                  </label>
                  <label className={styles.field}>
                    Business name (required for business referral applicants and reseller partners)
                    <input name="businessName" className={inputCls} suppressHydrationWarning />
                  </label>
                  <label className={styles.field}>
                    Business email (required for business referral applicants and reseller partners)
                    <input name="contactEmail" type="email" className={inputCls} suppressHydrationWarning />
                  </label>
                  <label className={styles.field}>
                    Business phone (required for business referral applicants and reseller partners)
                    <input name="contactPhone" className={inputCls} suppressHydrationWarning />
                  </label>
                  <label className={styles.field}>
                    Business address (required for business referral applicants and reseller partners)
                    <input name="businessAddress" className={inputCls} suppressHydrationWarning />
                  </label>
                  <label className={styles.field}>
                    City
                    <input name="city" className={inputCls} suppressHydrationWarning />
                  </label>
                  <label className={styles.field}>
                    State
                    <input name="state" className={inputCls} suppressHydrationWarning />
                  </label>
                  <label className={styles.field}>
                    PAN
                    <input name="pan" className={`${inputCls} uppercase`} suppressHydrationWarning />
                  </label>
                  <label className={styles.field}>
                    Bank IFSC
                    <input name="ifsc" className={`${inputCls} uppercase`} suppressHydrationWarning />
                  </label>
                  <label className={styles.field}>
                    Bank account (last 4 digits)
                    <input name="accountLast4" inputMode="numeric" maxLength={4} className={inputCls} suppressHydrationWarning />
                  </label>
                  <label className={`${styles.field} ${styles.fieldWide}`}>
                    GSTIN (optional for Referral Partner; required for Reseller Partner)
                    <input name="gstin" className={`${inputCls} uppercase`} suppressHydrationWarning />
                  </label>
                </div>
                <p className={styles.formNote}>
                  Referral Partner: HSP invoices the customer and pays eligible referral commission on genuine referred
                  purchases. Reseller Partner: GSTIN is verified before eligibility; reseller margin and end-customer
                  invoicing follow the approved reseller policy. For both categories, your own purchases do not earn referral
                  commission.
                </p>
                <label className={styles.agreement}>
                  <input type="checkbox" name="agree" suppressHydrationWarning />
                  <span>
                    I accept the HSP partner agreement ({AGREEMENT_VERSION}): HSP is the seller of record for referral
                    commissions; commission is paid on realised, delivered eligible sales after returns; new leads are
                    protected for 90 days.
                  </span>
                </label>
                <button className={`${btnCls} ${styles.submit}`} suppressHydrationWarning>Submit application</button>
              </Card>
            </div>
          </form>
        )}
      </div>
    </main>
  );
}
