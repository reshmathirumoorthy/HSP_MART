import type { ReactNode } from "react";
import {
  onboardingAgreementAction,
  onboardingDocumentAction,
  onboardingProfileAction,
} from "@/app/partner/actions";
import type { Locale, MessageKey } from "@/lib/i18n/dict";
import { dateLabel } from "@/lib/portalFilters";
import styles from "./onboarding.module.css";
import {
  BACKEND_MESSAGE_KEYS,
  FLASH_MESSAGE_KEYS,
  documentTypeLabel,
  formatMessage,
  requirementLabel,
  statusLabel,
  stepLabel,
  translateMessage,
  type Translate,
} from "./messages";

const RETURN_TO = "/franchise/onboarding";

export type Step = { key: string; label: string; complete: boolean; requirements: string[] };

export type Profile = {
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

export type OnboardingDocument = {
  id: string;
  documentType: string;
  filename: string;
  contentType: string;
  sizeBytes: number;
  createdAt: string | Date;
};

export type Territory = {
  id: string;
  name: string;
  city: string;
  district: string;
  state: string;
  status: string;
};

export type OnboardingData = {
  partner: { id: string; code: string; type: string; status: string; kycVerifiedAt: string | Date | null } | null;
  profile: Profile | null;
  documents: OnboardingDocument[];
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
  agreement: {
    version: string;
    acceptedVersion: string | null;
    acceptedAt: string | Date | null;
    acceptedBy: string | null;
  };
  documentTypes: { key: string; label: string }[];
  canEdit: boolean;
};

type ProfileField = {
  key: keyof Profile;
  labelKey: MessageKey;
  maxLength: number;
  inputType?: "text" | "email" | "tel";
  wide?: boolean;
};

const PROFILE_FIELDS: readonly ProfileField[] = [
  { key: "businessName", labelKey: "franchise.onboarding.field.businessName", maxLength: 160 },
  { key: "contactName", labelKey: "franchise.onboarding.field.contactName", maxLength: 120 },
  { key: "contactEmail", labelKey: "franchise.onboarding.field.contactEmail", maxLength: 200, inputType: "email" },
  { key: "contactPhone", labelKey: "franchise.onboarding.field.contactPhone", maxLength: 40, inputType: "tel" },
  { key: "businessAddress", labelKey: "franchise.onboarding.field.businessAddress", maxLength: 500, wide: true },
  { key: "city", labelKey: "franchise.onboarding.field.city", maxLength: 120 },
  { key: "state", labelKey: "franchise.onboarding.field.state", maxLength: 80 },
  { key: "businessDistrict", labelKey: "franchise.onboarding.field.businessDistrict", maxLength: 120 },
  { key: "businessPostalCode", labelKey: "franchise.onboarding.field.businessPostalCode", maxLength: 20 },
];

function Card({
  title,
  hint,
  wide = false,
  testId,
  children,
}: {
  title: string;
  hint?: string;
  wide?: boolean;
  testId?: string;
  children: ReactNode;
}) {
  return (
    <section className={`${styles.card} ${wide ? styles.cardWide : ""}`.trim()} data-testid={testId}>
      <div className={styles.cardHeader}>
        <h2 className={styles.cardTitle}>{title}</h2>
        {hint && <span className={styles.cardHint}>{hint}</span>}
      </div>
      <div className={styles.cardBody}>{children}</div>
    </section>
  );
}

function Detail({ label, value, testId }: { label: string; value: string; testId?: string }) {
  return (
    <div className={styles.detailRow} data-testid={testId}>
      <dt className={styles.detailLabel}>{label}</dt>
      <dd className={styles.detailValue}>{value}</dd>
    </div>
  );
}

function fileSizeLabel(t: Translate, bytes: number): string {
  return bytes >= 1024 * 1024
    ? formatMessage(t, "franchise.onboarding.file.megabytes", { value: (bytes / (1024 * 1024)).toFixed(1) })
    : formatMessage(t, "franchise.onboarding.file.kilobytes", { value: String(Math.max(1, Math.ceil(bytes / 1024))) });
}

function FlashNotice({ flash, t }: { flash: { error?: string; ok?: string }; t: Translate }) {
  const error = Boolean(flash.error);
  const ok = !error && Boolean(flash.ok);
  if (!error && !ok) return null;

  const message = error
    ? translateMessage(t, flash.error, BACKEND_MESSAGE_KEYS)
    : translateMessage(t, flash.ok, FLASH_MESSAGE_KEYS);

  return (
    <p
      data-testid={error ? "flash-error" : "flash-ok"}
      role={error ? "alert" : "status"}
      className={`${styles.flash} ${error ? styles.flashError : styles.flashOk}`}
    >
      {message}
    </p>
  );
}

export function OnboardingSections({
  data,
  flash,
  t,
  locale,
}: {
  data: OnboardingData;
  flash: { error?: string; ok?: string };
  t: Translate;
  locale: Locale;
}) {
  const { partner, profile, documents, territories, onboarding, agreement, documentTypes, canEdit } = data;
  const completed = onboarding.status === "completed";
  const readyForReview = onboarding.readyForReview;
  const statusTone = completed || readyForReview ? styles.statusChipGood : styles.statusChipWarn;
  const kycValue = partner?.kycVerifiedAt
    ? `${t("franchise.status.verified")} · ${dateLabel(partner.kycVerifiedAt)}`
    : t("franchise.status.pending");
  const ineligibleReason = onboarding.eligibilityReason
    ? translateMessage(t, onboarding.eligibilityReason)
    : t("franchise.onboarding.error.noProfile");
  const missing = onboarding.missing
    .map((item) => requirementLabel(t, item, onboarding.agreementVersion))
    .filter(Boolean)
    .join("; ");
  const agreementAccepted = agreement.acceptedVersion === agreement.version;

  return (
    <div className={styles.page} lang={locale} data-testid="franchise-onboarding-page">
      <header className={styles.header}>
        <div className={styles.headerCopy}>
          <p className={styles.eyebrow}>{t("franchise.onboarding.eyebrow")}</p>
          <h1 className={styles.title}>{t("franchise.onboarding.title")}</h1>
          <p className={styles.description}>{t("franchise.onboarding.description")}</p>
          <p className={styles.saveNote}>{t("franchise.onboarding.saveResume")}</p>
        </div>
        <div className={styles.headerStatus}>
          <div className={styles.statusRow}>
            <span className={styles.statusChip} data-testid="franchise-onboarding-status-label">
              {t("franchise.onboarding.status")}
            </span>
            <span className={`${styles.statusChip} ${statusTone}`} data-testid="franchise-onboarding-status">
              {statusLabel(t, onboarding.status)}
            </span>
          </div>
          {partner && <span className={styles.code}>{`${t("franchise.onboarding.code")}: ${partner.code}`}</span>}
          {partner && <span className={styles.code}>{`${t("franchise.onboarding.kyc")}: ${kycValue}`}</span>}
        </div>
      </header>

      <FlashNotice flash={flash} t={t} />

      {(!partner || !onboarding.eligible) && (
        <p className={`${styles.notice} ${styles.noticeWarn}`} data-testid="franchise-onboarding-ineligible">
          {formatMessage(t, "franchise.onboarding.ineligibleNotice", { reason: ineligibleReason })}
        </p>
      )}
      {completed && (
        <p className={`${styles.notice} ${styles.noticeGood}`} data-testid="franchise-onboarding-completed">
          {formatMessage(t, "franchise.onboarding.completedNotice", {
            date: onboarding.completedAt ? dateLabel(onboarding.completedAt) : t("franchise.onboarding.notAvailable"),
          })}
        </p>
      )}
      {!completed && readyForReview && (
        <p className={`${styles.notice} ${styles.noticeGood}`} data-testid="franchise-onboarding-ready">
          {t("franchise.onboarding.readyNotice")}
        </p>
      )}

      <div className={styles.grid}>
        <Card
          title={t("franchise.onboarding.progressTitle")}
          wide
          testId="franchise-onboarding-progress"
        >
          {onboarding.steps.length === 0 ? (
            <p className={styles.empty}>{t("franchise.onboarding.noSteps")}</p>
          ) : (
            <ol className={styles.steps}>
              {onboarding.steps.map((step, index) => {
                const requirements = step.requirements
                  .map((requirement) => requirementLabel(t, requirement, onboarding.agreementVersion))
                  .filter(Boolean);
                return (
                  <li
                    key={step.key}
                    className={`${styles.step} ${step.complete ? styles.stepComplete : ""}`.trim()}
                    data-testid={`franchise-onboarding-step-${step.key}`}
                  >
                    <span className={styles.stepIndex}>{String(index + 1).padStart(2, "0")}</span>
                    <p className={styles.stepLabel}>{stepLabel(t, step.key)}</p>
                    <p className={styles.stepMeta}>
                      {step.complete ? t("franchise.onboarding.complete") : t("franchise.onboarding.pending")}
                    </p>
                    {!step.complete && requirements.length > 0 && (
                      <ul className={styles.requirements}>
                        {requirements.map((requirement, requirementIndex) => (
                          <li key={`${step.key}-${requirementIndex}`}>{requirement}</li>
                        ))}
                      </ul>
                    )}
                  </li>
                );
              })}
            </ol>
          )}
          {missing && <p className={styles.cardMeta}>{formatMessage(t, "franchise.onboarding.remaining", { items: missing })}</p>}
        </Card>

        {partner && (
          <>
            <Card
              title={t("franchise.onboarding.profile.title")}
              hint={t("franchise.onboarding.profile.description")}
              testId="franchise-onboarding-profile"
            >
              {!canEdit && <p className={styles.notice}>{t("franchise.onboarding.profile.readonly")}</p>}
              <form action={onboardingProfileAction} className={styles.formGrid} data-testid="franchise-onboarding-profile-form">
                <input type="hidden" name="returnTo" value={RETURN_TO} />
                {PROFILE_FIELDS.map((field) => {
                  const label = t(field.labelKey);
                  return (
                    <label
                      key={field.key}
                      className={`${styles.field} ${field.wide ? styles.fieldWide : ""}`.trim()}
                    >
                      <span className={styles.label}>{label}</span>
                      <input
                        className={styles.input}
                        type={field.inputType ?? "text"}
                        name={field.key}
                        aria-label={label}
                        data-testid={`franchise-onboarding-profile-${field.key}`}
                        maxLength={field.maxLength}
                        required
                        disabled={!canEdit}
                        defaultValue={profile?.[field.key] ?? ""}
                      />
                    </label>
                  );
                })}
                {canEdit && (
                  <div className={styles.actions}>
                    <button type="submit" className={styles.button} data-testid="franchise-onboarding-profile-submit">
                      {t("franchise.onboarding.profile.submit")}
                    </button>
                  </div>
                )}
              </form>
              <p className={styles.sensitiveNote}>{t("franchise.onboarding.profile.notice")}</p>
            </Card>

            <Card title={t("franchise.onboarding.agreement.title")} testId="franchise-onboarding-agreement">
              <dl className={styles.details}>
                <Detail
                  label={t("franchise.onboarding.agreement.currentVersion")}
                  value={agreement.version}
                  testId="franchise-onboarding-agreement-version"
                />
                <Detail
                  label={t("franchise.onboarding.agreement.acceptedVersion")}
                  value={agreement.acceptedVersion ?? t("franchise.onboarding.agreement.notAccepted")}
                  testId="franchise-onboarding-agreement-accepted"
                />
                <Detail
                  label={t("franchise.onboarding.agreement.acceptedAt")}
                  value={
                    agreement.acceptedAt
                      ? dateLabel(agreement.acceptedAt)
                      : t("franchise.onboarding.notAvailable")
                  }
                />
              </dl>
              <p className={styles.cardHint}>{t("franchise.onboarding.agreement.note")}</p>
              {agreementAccepted && <p className={`${styles.notice} ${styles.noticeGood}`}>{t("franchise.onboarding.agreement.accepted")}</p>}
              {canEdit && !agreementAccepted && (
                <form action={onboardingAgreementAction} data-testid="franchise-onboarding-agreement-form">
                  <input type="hidden" name="returnTo" value={RETURN_TO} />
                  <button type="submit" className={styles.button} data-testid="franchise-onboarding-agreement-submit">
                    {formatMessage(t, "franchise.onboarding.agreement.accept", { version: agreement.version })}
                  </button>
                </form>
              )}
            </Card>

            <Card
              title={t("franchise.onboarding.documents.title")}
              hint={t("franchise.onboarding.documents.description")}
              wide
              testId="franchise-onboarding-documents"
            >
              {documents.length === 0 ? (
                <p className={styles.empty} data-testid="franchise-onboarding-documents-empty">
                  {t("franchise.onboarding.documents.empty")}
                </p>
              ) : (
                <ul className={styles.documentList}>
                  {documents.map((document) => (
                    <li key={document.id}>
                      <a
                        className={styles.documentLink}
                        href={`/api/files/${document.id}`}
                        download
                        data-testid={`franchise-onboarding-document-${document.id}`}
                      >
                        <span>
                          <span className={styles.documentTitle}>{documentTypeLabel(t, document.documentType)}</span>
                          <span className={styles.documentFilename}>{document.filename}</span>
                        </span>
                        <span className={styles.documentMeta}>
                          {`${fileSizeLabel(t, document.sizeBytes)} · ${formatMessage(t, "franchise.onboarding.documents.uploaded", { date: dateLabel(document.createdAt) })}`}
                        </span>
                      </a>
                    </li>
                  ))}
                </ul>
              )}
              <p className={styles.cardHint}>{t("franchise.onboarding.documents.note")}</p>
              {canEdit ? (
                <div className={styles.uploadGrid}>
                  {documentTypes.map((type) => {
                    const label = documentTypeLabel(t, type.key);
                    return (
                      <form
                        key={type.key}
                        action={onboardingDocumentAction}
                        className={styles.uploadCard}
                        data-testid={`franchise-onboarding-document-form-${type.key}`}
                      >
                        <input type="hidden" name="returnTo" value={RETURN_TO} />
                        <input type="hidden" name="documentType" value={type.key} />
                        <p className={styles.uploadTitle}>{label}</p>
                        <label className={styles.field}>
                          <span className={styles.label}>
                            {formatMessage(t, "franchise.onboarding.documents.chooseFile", { type: label })}
                          </span>
                          <input
                            className={styles.fileInput}
                            type="file"
                            name="file"
                            accept=".pdf,.png,.jpg,.jpeg"
                            required
                            aria-label={formatMessage(t, "franchise.onboarding.documents.chooseFile", { type: label })}
                            data-testid={`franchise-onboarding-document-file-${type.key}`}
                          />
                        </label>
                        <button
                          type="submit"
                          className={styles.buttonGhost}
                          data-testid={`franchise-onboarding-document-submit-${type.key}`}
                        >
                          {t("franchise.onboarding.documents.upload")}
                        </button>
                      </form>
                    );
                  })}
                </div>
              ) : (
                <p className={styles.notice} data-testid="franchise-onboarding-documents-readonly">
                  {t("franchise.onboarding.documents.readonly")}
                </p>
              )}
            </Card>

            <Card title={t("franchise.onboarding.territory.title")} wide testId="franchise-onboarding-territories">
              {territories.length === 0 ? (
                <p className={styles.empty} data-testid="franchise-onboarding-territories-empty">
                  {t("franchise.onboarding.territory.empty")}
                </p>
              ) : (
                <div className={styles.tableWrap}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th className={styles.th}>{t("franchise.onboarding.territory.name")}</th>
                        <th className={styles.th}>{t("franchise.onboarding.territory.area")}</th>
                        <th className={styles.th}>{t("franchise.onboarding.territory.status")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {territories.map((territory) => (
                        <tr key={territory.id} data-testid={`franchise-onboarding-territory-${territory.id}`}>
                          <td className={styles.td}>{territory.name}</td>
                          <td className={styles.td}>
                            {[territory.city, territory.district, territory.state].filter(Boolean).join(", ")}
                          </td>
                          <td className={`${styles.td} ${styles.tdStatus}`}>
                            <span
                              className={`${styles.statusChip} ${territory.status === "active" ? styles.statusChipGood : styles.statusChipWarn}`}
                            >
                              {statusLabel(t, territory.status)}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p className={styles.cardHint}>{t("franchise.onboarding.territory.note")}</p>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}
