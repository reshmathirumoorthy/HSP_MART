import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, when } from "../api";
import { Badge, btn, btnGhost, Card, ErrorText, Field, input, Loading, PageTitle, useAction } from "../ui";

type Step = { key: string; label: string; complete: boolean; requirements: string[] };
type Row = {
  id: string;
  code: string;
  name: string | null;
  email: string | null;
  partnerStatus: string;
  kycVerifiedAt: string | null;
  onboardingStatus: string;
  readyForReview: boolean;
  missing: string[];
  steps: Step[];
  completedAt: string | null;
};
type Counts = {
  total: number;
  notStarted: number;
  inProgress: number;
  completed: number;
  readyForReview: number;
};
type List = { rows: Row[]; counts: Counts };
type Document = {
  id: string;
  documentType: string;
  filename: string;
  contentType: string;
  sizeBytes: number;
  createdAt: string;
  uploadedByName: string | null;
  reviewStatus?: string | null;
  reviewNote?: string | null;
  reviewedBy?: string | null;
  reviewedAt?: string | null;
  isCurrent?: boolean;
};
type Territory = {
  id: string;
  name: string;
  state: string;
  district: string;
  city: string;
  status: string;
};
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
type Detail = {
  partner: {
    id: string;
    code: string;
    status: string;
    name: string | null;
    email: string | null;
    phone: string | null;
    kycVerifiedAt: string | null;
  };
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
    completedAt: string | null;
    completedBy: string | null;
    agreementVersion: string;
  };
  agreement: {
    version: string;
    acceptedVersion: string | null;
    acceptedAt: string | null;
    acceptedBy: string | null;
  };
};

const FINANCE = ["hsp_admin", "hsp_finance"];
const KEY = [["onboarding"], ["franchise"], ["partners"]];
const DOCUMENT_TYPES = [
  ["gst_certificate", "GST certificate"],
  ["address_proof", "Business address proof"],
  ["bank_proof", "Bank account proof"],
] as const;
const REVIEW_NOTE_MIN = 5;
const REVIEW_NOTE_MAX = 1000;

type ReviewStatus = "missing" | "submitted" | "approved" | "rejected";
const REVIEW_STATUS_LABEL: Record<ReviewStatus, string> = {
  missing: "Missing · Not uploaded",
  submitted: "Submitted · Awaiting review",
  approved: "Approved",
  rejected: "Rejected · Corrections required",
};

const size = (bytes: number) =>
  bytes >= 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(1)} MB` : `${Math.max(1, Math.ceil(bytes / 1024))} KB`;

const reviewStatus = (doc: Document | undefined): ReviewStatus => {
  if (!doc) return "missing";
  const status = doc.reviewStatus ?? "submitted";
  return status === "approved" || status === "rejected" ? status : "submitted";
};

export default function Onboarding({ role }: { role: string }) {
  const canManage = FINANCE.includes(role);
  const [status, setStatus] = useState("all");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<string | null>(null);

  const path = (() => {
    const params = new URLSearchParams();
    if (status !== "all") params.set("status", status);
    if (search.trim()) params.set("search", search.trim());
    const suffix = params.toString();
    return `/admin/franchise/onboarding${suffix ? `?${suffix}` : ""}`;
  })();
  const q = useQuery({ queryKey: ["onboarding", path], queryFn: () => api<List>(path) });

  if (q.error) {
    return (
      <div className="space-y-3" data-testid="onboarding-error">
        <PageTitle>Franchise onboarding</PageTitle>
        <ErrorText error={q.error} />
        <button className={btnGhost} data-testid="onboarding-retry" onClick={() => q.refetch()}>Retry</button>
      </div>
    );
  }
  if (q.isLoading || !q.data) return <div data-testid="onboarding-loading"><Loading /></div>;

  const { rows, counts } = q.data;

  return (
    <div className="space-y-6">
      <PageTitle>Franchise onboarding</PageTitle>
      <p className="text-sm text-muted">
        Approved franchises complete their profile, documents and agreement themselves. Only HSP admin and finance can mark onboarding complete.
      </p>
      {!canManage && <p className="text-sm text-bad">Only HSP admin and finance can review onboarding.</p>}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Card title="All franchises"><p className="text-2xl font-semibold tabular-nums" data-testid="onboarding-count-total">{counts.total}</p></Card>
        <Card title="Not started"><p className="text-2xl font-semibold tabular-nums" data-testid="onboarding-count-not-started">{counts.notStarted}</p></Card>
        <Card title="In progress"><p className="text-2xl font-semibold tabular-nums text-warn" data-testid="onboarding-count-in-progress">{counts.inProgress}</p></Card>
        <Card title="Completed"><p className="text-2xl font-semibold tabular-nums text-good" data-testid="onboarding-count-completed">{counts.completed}</p></Card>
        <Card title="Ready for review"><p className="text-2xl font-semibold tabular-nums" data-testid="onboarding-count-ready">{counts.readyForReview}</p></Card>
      </div>

      <Card title="Onboarding queue" testId="onboarding-queue" action={
        <div className="flex flex-wrap gap-2">
          <Field label="Status">
            <select aria-label="Filter onboarding by status" data-testid="onboarding-filter-status" className={`${input} w-auto`}
              value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="all">All</option>
              <option value="not_started">Not started</option>
              <option value="in_progress">In progress</option>
              <option value="completed">Completed</option>
            </select>
          </Field>
          <Field label="Search">
            <input aria-label="Search onboarding" data-testid="onboarding-search" className={`${input} w-56`} value={search}
              onChange={(e) => setSearch(e.target.value)} placeholder="Code, name or email" />
          </Field>
        </div>
      }>
        {!rows.length && <p className="text-sm text-muted" data-testid="onboarding-empty">No franchises match these filters.</p>}
        <div className="space-y-3" data-testid="onboarding-list">
          {rows.map((row) => {
            const done = row.steps.filter((s) => s.complete).length;
            return (
              <section key={row.id} className="rounded-lg border border-line p-3" data-testid={`onboarding-row-${row.id}`}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-medium">{row.name || row.code} <Badge>{row.onboardingStatus}</Badge></p>
                    <p className="text-xs text-muted">{row.code} · {row.email || "No email"} · Partner <Badge>{row.partnerStatus}</Badge></p>
                    <p className="mt-1 text-xs text-muted">
                      Progress {done}/{row.steps.length} steps · KYC {row.kycVerifiedAt ? `verified ${when(row.kycVerifiedAt)}` : "pending"}
                      {row.completedAt ? ` · completed ${when(row.completedAt)}` : ""}
                    </p>
                    {row.readyForReview && <p className="mt-1 text-xs text-good" data-testid={`onboarding-ready-${row.id}`}>Ready for HSP review</p>}
                    {!row.readyForReview && row.missing.length > 0 && (
                      <p className="mt-1 text-xs text-muted" data-testid={`onboarding-missing-${row.id}`}>
                        Pending: {row.missing.slice(0, 2).join("; ")}{row.missing.length > 2 ? "…" : ""}
                      </p>
                    )}
                  </div>
                  <button className={btnGhost} data-testid={`onboarding-view-${row.id}`} onClick={() => setSelected(selected === row.id ? null : row.id)}>
                    {selected === row.id ? "Hide details" : "View details"}
                  </button>
                </div>
                {selected === row.id && <OnboardingDetail id={row.id} canManage={canManage} />}
              </section>
            );
          })}
        </div>
      </Card>
    </div>
  );
}

function OnboardingDetail({ id, canManage }: { id: string; canManage: boolean }) {
  const q = useQuery({
    queryKey: ["onboarding", "detail", id],
    queryFn: () => api<{ onboarding: Detail }>(`/admin/franchise/onboarding/${id}`),
  });
  const complete = useAction(`/admin/franchise/onboarding/${id}/complete`, [...KEY, ["onboarding", "detail", id]]);

  if (q.error) {
    return (
      <div className="mt-3 space-y-2" data-testid={`onboarding-detail-error-${id}`}>
        <ErrorText error={q.error} />
        <button className={btnGhost} data-testid={`onboarding-detail-retry-${id}`} onClick={() => q.refetch()}>Retry details</button>
      </div>
    );
  }
  if (q.isLoading || !q.data) return <div className="mt-3" data-testid={`onboarding-detail-loading-${id}`}><Loading /></div>;

  const d = q.data.onboarding;
  const profile = d.profile;

  return (
    <div className="mt-3 space-y-4" data-testid={`onboarding-detail-${id}`}>
      {!d.onboarding.eligible && <ErrorText error={d.onboarding.eligibilityReason ?? "Franchise is not eligible for onboarding."} />}

      <div data-testid={`onboarding-steps-${id}`} className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        {d.onboarding.steps.map((step) => (
          <div key={step.key} className="rounded-md border border-line p-2 text-xs" data-testid={`onboarding-step-${id}-${step.key}`}>
            <p className="font-medium">{step.label}</p>
            <p className={step.complete ? "text-good" : "text-warn"}>{step.complete ? "Complete" : step.requirements[0] ?? "Pending"}</p>
          </div>
        ))}
      </div>

      <dl className="grid gap-x-6 gap-y-2 rounded-md bg-stone-50 p-3 text-sm sm:grid-cols-2" data-testid={`onboarding-profile-${id}`}>
        <div><dt className="text-xs uppercase text-muted">Franchise</dt><dd>{d.partner.code} · {d.partner.name || "—"}</dd></div>
        <div><dt className="text-xs uppercase text-muted">Contact</dt><dd>{[profile?.contactName, profile?.contactEmail, profile?.contactPhone].filter(Boolean).join(" · ") || "—"}</dd></div>
        <div><dt className="text-xs uppercase text-muted">Business</dt><dd>{profile?.businessName || "—"}</dd></div>
        <div><dt className="text-xs uppercase text-muted">Address</dt><dd>
          {[profile?.businessAddress, profile?.city, profile?.businessDistrict, profile?.state, profile?.businessPostalCode].filter(Boolean).join(", ") || "—"}
        </dd></div>
        <div><dt className="text-xs uppercase text-muted">Agreement</dt><dd data-testid={`onboarding-agreement-${id}`}>
          {d.agreement.acceptedVersion === d.agreement.version ? `Accepted ${d.agreement.version} · ${when(d.agreement.acceptedAt)}` : `Current version ${d.agreement.version} not yet accepted`}
        </dd></div>
        <div><dt className="text-xs uppercase text-muted">Completed by</dt><dd>{d.onboarding.completedBy || "—"}</dd></div>
      </dl>

      <section data-testid={`onboarding-documents-${id}`}>
        <h3 className="mb-2 text-sm font-medium">Business documents</h3>
        <p className="mb-2 text-xs text-muted">
          Approving documents does not complete onboarding; use Complete onboarding after all requirements pass.
        </p>
        {!d.documents.length && (
          <p className="mb-2 text-xs text-muted" data-testid={`onboarding-documents-empty-${id}`}>No documents uploaded yet.</p>
        )}
        <div className="space-y-3">
          {DOCUMENT_TYPES.map(([type, label]) => {
            const doc = d.documents.find((item) => item.documentType === type);
            const status = reviewStatus(doc);
            return (
              <div key={type} className="rounded-md border border-line p-3 text-sm" data-testid={`onboarding-document-row-${id}-${type}`}>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="font-medium">{label}</p>
                    <p className="text-xs text-muted">
                      {doc ? `Uploaded by ${doc.uploadedByName || "unknown"} · ${when(doc.createdAt)}` : "Not uploaded"}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge>{status}</Badge>
                    <span className="text-xs text-muted">{REVIEW_STATUS_LABEL[status]}</span>
                  </div>
                </div>
                {doc && (
                  <a className={`${btnGhost} mt-2`} data-testid={`onboarding-document-${doc.id}`} href={`/api/files/${doc.id}`} download>
                    {doc.filename} ({size(doc.sizeBytes)})
                  </a>
                )}
                {doc?.reviewNote && <p className="mt-2 text-xs text-muted">Review note: {doc.reviewNote}</p>}
                {doc?.reviewedBy && (
                  <p className="mt-1 text-xs text-muted">
                    Reviewed by {doc.reviewedBy}{doc.reviewedAt ? ` · ${when(doc.reviewedAt)}` : ""}
                  </p>
                )}
                {canManage && doc && status === "submitted" && doc.isCurrent !== false && (
                  <DocumentReviewActions partnerId={id} documentId={doc.id} label={label} />
                )}
              </div>
            );
          })}
        </div>
      </section>

      <section data-testid={`onboarding-territories-${id}`}>
        <h3 className="mb-2 text-sm font-medium">Active territories</h3>
        {!d.territories.length && <p className="text-sm text-muted">No territories are assigned to this franchise.</p>}
        <div className="flex flex-wrap gap-2">
          {d.territories.map((t) => (
            <span key={t.id} className="rounded border border-line px-2 py-1 text-xs" data-testid={`onboarding-territory-${id}-${t.id}`}>
              {t.name} · {[t.city, t.district, t.state].filter(Boolean).join(", ")} <Badge>{t.status}</Badge>
            </span>
          ))}
        </div>
      </section>

      {canManage && (
        <div className="flex flex-wrap items-center gap-2">
          <button className={btn} data-testid={`onboarding-complete-${id}`} disabled={complete.pending || d.onboarding.status === "completed"}
            onClick={() => {
              const message = d.onboarding.readyForReview
                ? `Mark onboarding complete for ${d.partner.code}? All requirements have been checked.`
                : `${d.partner.code} has missing requirements. Complete it anyway?`;
              if (window.confirm(message)) complete.run({}, "Onboarding completed");
            }}>
            {d.onboarding.status === "completed" ? "Onboarding completed" : "Complete onboarding"}
          </button>
          <div className="min-w-0">{complete.feedback}</div>
        </div>
      )}
    </div>
  );
}

function DocumentReviewActions({ partnerId, documentId, label }: { partnerId: string; documentId: string; label: string }) {
  const review = useAction(`/admin/franchise/onboarding/documents/${documentId}/review`, [
    ...KEY,
    ["onboarding", "detail", partnerId],
  ]);
  const [note, setNote] = useState("");
  const trimmed = note.trim();
  const validNote = trimmed.length >= REVIEW_NOTE_MIN && trimmed.length <= REVIEW_NOTE_MAX;
  const noteId = `onboarding-review-note-${documentId}`;
  const counterId = `${noteId}-count`;

  return (
    <div className="mt-3 rounded-md bg-stone-50 p-3" data-testid={`onboarding-review-${documentId}`}>
      <div className="flex flex-wrap gap-2">
        <button className={btn} data-testid={`onboarding-document-approve-${documentId}`} disabled={review.pending}
          onClick={() => review.run({ decision: "approved" }, `${label} approved`)}>
          {review.pending ? "Reviewing…" : "Approve"}
        </button>
        <button className={btnGhost} data-testid={`onboarding-document-reject-${documentId}`} disabled={review.pending || !validNote}
          onClick={() => {
            if (!validNote) return;
            review.run({ decision: "rejected", note: trimmed }, `${label} rejected`);
          }}>
          {review.pending ? "Reviewing…" : "Reject"}
        </button>
      </div>
      <div className="mt-2 max-w-md">
        <label className="mb-1 block text-xs text-muted" htmlFor={noteId}>Rejection note</label>
        <textarea id={noteId} aria-describedby={counterId} className={`${input} w-full`} rows={2}
          data-testid={`onboarding-document-note-${documentId}`} maxLength={REVIEW_NOTE_MAX} value={note}
          onChange={(e) => setNote(e.target.value)} placeholder="What needs to change" disabled={review.pending} />
        <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
          <span id={counterId} aria-live="polite" data-testid={`onboarding-document-note-count-${documentId}`}>
            {trimmed.length}/{REVIEW_NOTE_MAX} characters
          </span>
          {trimmed.length > 0 && !validNote && (
            <span role="alert" className="text-bad">Enter at least {REVIEW_NOTE_MIN} characters.</span>
          )}
        </div>
      </div>
      <div className="mt-2">{review.feedback}</div>
    </div>
  );
}
