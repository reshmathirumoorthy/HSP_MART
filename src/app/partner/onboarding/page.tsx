import type { Metadata } from "next";
import { api } from "@/lib/api";
import { requireRole } from "@/lib/auth/dal";
import { type Role } from "@/lib/auth/token";
import { PortalShell } from "@/components/portal/PortalShell";
import { Badge, btnCls, btnGhostCls, Card, Flash, inputCls, Row } from "@/components/portal/ui";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import { onboardingAgreementAction, onboardingDocumentAction, onboardingProfileAction } from "../actions";
import { partnerNav } from "../nav";
import styles from "../partner-pages.module.css";

export const metadata: Metadata = { title: "Franchise onboarding", robots: { index: false } };

type Step = { key: string; label: string; complete: boolean; requirements: string[] };
type Profile = {
  businessName: string | null;
  contactName: string | null;
  contactEmail: string | null;
  contactPhone: string | null;
  businessAddress: string | null;
  city: string | null;
  state: string | null;
  businessDistrict: string | null;
  businessPostalCode: string | null;
};
type Document = {
  id: string;
  documentType: string;
  filename: string;
  contentType: string;
  sizeBytes: number;
  createdAt: string | Date;
};
type Territory = { id: string; name: string; city: string; district: string; state: string; status: string };
type OnboardingData = {
  partner: { id: string; code: string; type: string; status: string; kycVerifiedAt: string | Date | null } | null;
  profile: Profile | null;
  documents: Document[];
  territories: Territory[];
  onboarding: {
    status: string;
    eligible: boolean;
    eligibilityReason: string | null;
    steps: Step[];
    missing: string[];
    readyForReview: boolean;
    completedAt: string | Date | null;
    agreementVersion: string;
  };
  agreement: { version: string; acceptedVersion: string | null; acceptedAt: string | Date | null; acceptedBy: string | null };
  documentTypes: { key: string; label: string }[];
  canEdit: boolean;
};

const date = (value: string | Date | null) =>
  value ? new Date(value).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium" }) : "—";
const size = (bytes: number) =>
  bytes >= 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(1)} MB` : `${Math.max(1, Math.ceil(bytes / 1024))} KB`;

export default async function PartnerOnboarding({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; ok?: string }>;
}) {
  await loadSiteData();
  const user = await requireRole(["franchise"] as Role[], "/partner/onboarding");
  const { t } = await getT();
  const flash = await searchParams;
  const data = await api.get<OnboardingData>("/partner/onboarding");

  return (
    <PortalShell title={t("partner.nav.onboarding")} user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        <Flash error={flash.error} ok={flash.ok} />

        {!data.partner && (
          <Card title="No franchise profile">
            <p data-testid="onboarding-no-profile" className={styles.emptyState}>
              No franchise profile is linked to this account. Contact HSP.
            </p>
          </Card>
        )}

        {data.partner && (
          <>
            <div className={styles.summaryStrip}>
              <span>
                Code: <strong>{data.partner.code}</strong>
              </span>
              <Badge testId="onboarding-status" tone={data.onboarding.status === "completed" ? "good" : "warn"}>
                {data.onboarding.status.replaceAll("_", " ")}
              </Badge>
              <span>
                KYC: <strong>{data.partner.kycVerifiedAt ? `verified ${date(data.partner.kycVerifiedAt)}` : "pending"}</strong>
              </span>
            </div>

            {!data.onboarding.eligible && data.onboarding.eligibilityReason && (
              <p data-testid="onboarding-ineligible" role="alert" className={`${styles.callout} ${styles.calloutWarn}`}>
                {data.onboarding.eligibilityReason}
              </p>
            )}
            {data.onboarding.status === "completed" && (
              <p data-testid="onboarding-completed" className={`${styles.callout} ${styles.calloutGood}`}>
                Onboarding completed{data.onboarding.completedAt ? ` on ${date(data.onboarding.completedAt)}` : ""}. Contact HSP for changes.
              </p>
            )}
            {data.onboarding.readyForReview && (
              <p data-testid="onboarding-ready" className={`${styles.callout} ${styles.calloutGood}`}>
                All requirements are submitted. HSP will review and complete onboarding.
              </p>
            )}

            <Card title="Onboarding progress">
              <ol data-testid="onboarding-progress" className={styles.statGrid5}>
                {data.onboarding.steps.map((step, i) => (
                  <li key={step.key} data-testid={`onboarding-step-${step.key}`} className={styles.miniStat}>
                    <p className={styles.miniStatLabel}>Step 0{i + 1}</p>
                    <p className="mt-1 text-sm font-semibold text-[#F7F2E9]">{step.label}</p>
                    <p className={step.complete ? "mt-1 text-xs text-[#D8B879]" : "mt-1 text-xs text-[#B6A692]"}>
                      {step.complete ? "Complete" : step.requirements[0] ?? "Pending"}
                    </p>
                  </li>
                ))}
              </ol>
              {data.onboarding.missing.length > 0 && (
                <p data-testid="onboarding-missing" className={styles.note}>
                  Remaining: {data.onboarding.missing.join("; ")}
                </p>
              )}
            </Card>

            <Card title="Business profile">
              {!data.canEdit && (
                <p className={styles.note} style={{ marginTop: 0, marginBottom: "0.9rem" }}>
                  Your business profile is read-only while onboarding is complete or under HSP review.
                </p>
              )}
              <form
                data-testid="onboarding-profile-form"
                action={onboardingProfileAction}
                className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
              >
                {(
                  [
                    ["businessName", "Business name", 160],
                    ["contactName", "Contact person", 120],
                    ["contactEmail", "Contact email", 200],
                    ["contactPhone", "Contact phone", 40],
                    ["businessAddress", "Business address", 500],
                    ["city", "City or service area", 120],
                    ["state", "State", 80],
                    ["businessDistrict", "District", 120],
                    ["businessPostalCode", "Postal code", 20],
                  ] as const
                ).map(([key, label, max]) => (
                  <label key={key} className={styles.field}>
                    <span className={styles.fieldLabel}>{label}</span>
                    <input
                      name={key}
                      aria-label={label}
                      data-testid={`onboarding-profile-${key}`}
                      className={inputCls}
                      maxLength={max}
                      required
                      disabled={!data.canEdit}
                      defaultValue={data.profile?.[key] ?? ""}
                    />
                  </label>
                ))}
                {data.canEdit && (
                  <div className="sm:col-span-2 lg:col-span-3">
                    <button type="submit" className={btnCls} data-testid="onboarding-profile-submit">
                      Save business profile
                    </button>
                  </div>
                )}
              </form>
              <p className={styles.note}>PAN, GSTIN and bank details are KYC records and cannot be changed here.</p>
            </Card>

            <Card title="Franchise agreement">
              <dl>
                <Row label="Current version" value={data.agreement.version} testId="onboarding-agreement-version" />
                <Row
                  label="Accepted version"
                  value={data.agreement.acceptedVersion ?? "Not accepted"}
                  testId="onboarding-agreement-accepted"
                />
                <Row label="Accepted at" value={date(data.agreement.acceptedAt)} />
              </dl>
              <p className={styles.note}>
                HSP supplies the agreement text. This action only records your acceptance of the current version.
              </p>
              {data.canEdit && data.agreement.acceptedVersion !== data.agreement.version && (
                <form action={onboardingAgreementAction} className="mt-4">
                  <button type="submit" className={btnCls} data-testid="onboarding-agreement-submit">
                    Accept agreement {data.agreement.version}
                  </button>
                </form>
              )}
            </Card>

            <Card title="Business documents" subtitle="Private PDF, PNG or JPEG files up to 10 MB. Only the latest upload of each type is reviewed.">
              {data.documents.length > 0 && (
                <ul className={styles.itemList} style={{ marginBottom: "1rem" }}>
                  {data.documents.map((doc) => (
                    <li key={doc.id} className={styles.itemRow}>
                      <a data-testid={`onboarding-document-${doc.id}`} href={`/api/files/${doc.id}`} download>
                        {doc.documentType.replaceAll("_", " ")} · {doc.filename} ({size(doc.sizeBytes)}) · uploaded{" "}
                        {date(doc.createdAt)}
                      </a>
                    </li>
                  ))}
                </ul>
              )}
              {data.canEdit ? (
                <div className={styles.statGrid3}>
                  {data.documentTypes.map((type) => (
                    <form
                      key={type.key}
                      data-testid={`onboarding-document-form-${type.key}`}
                      action={onboardingDocumentAction}
                      className={styles.itemRow}
                      style={{ display: "grid", gap: "0.75rem", alignContent: "start" }}
                    >
                      <input type="hidden" name="documentType" value={type.key} />
                      <label className={styles.field}>
                        <span className={styles.fieldLabel}>{type.label}</span>
                        <input
                          type="file"
                          name="file"
                          accept=".pdf,.png,.jpg,.jpeg"
                          required
                          aria-label={`Upload ${type.label}`}
                          data-testid={`onboarding-document-file-${type.key}`}
                          className={inputCls}
                        />
                      </label>
                      <button type="submit" className={btnGhostCls} data-testid={`onboarding-document-submit-${type.key}`}>
                        Upload
                      </button>
                    </form>
                  ))}
                </div>
              ) : (
                <p data-testid="onboarding-documents-readonly" className={styles.emptyState}>
                  Documents are read-only at this stage.
                </p>
              )}
            </Card>

            <Card title="Assigned territories">
              {data.territories.length === 0 ? (
                <p data-testid="onboarding-territories-empty" className={styles.emptyState}>
                  No territories are assigned to your franchise yet.
                </p>
              ) : (
                <div className={styles.tableWrap}>
                  <table data-testid="onboarding-territories-table" className={styles.table}>
                    <thead>
                      <tr>
                        <th>Territory</th>
                        <th>Area</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.territories.map((territory) => (
                        <tr key={territory.id} data-testid={`onboarding-territory-${territory.id}`}>
                          <td><strong>{territory.name}</strong></td>
                          <td>{[territory.city, territory.district, territory.state].filter(Boolean).join(", ")}</td>
                          <td>
                            <Badge tone={territory.status === "active" ? "good" : "neutral"}>{territory.status}</Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p className={styles.note}>Territory assignments are read-only. Contact HSP to correct them.</p>
            </Card>
          </>
        )}
      </div>
    </PortalShell>
  );
}
