import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api, inr, when } from "../api";
import { Badge, btn, btnGhost, Card, ErrorText, Field, input, Loading, PageTitle, useAction } from "../ui";

type Application = {
  id: string;
  code: string;
  status: string;
  city: string | null;
  state: string | null;
  pan: string | null;
  gstin: string | null;
  bankIfsc: string | null;
  bankAccountLast4: string | null;
  agreementVersion: string | null;
  agreementAcceptedAt: string | null;
  kycVerifiedAt: string | null;
  rejectionReason: string | null;
  rejectedAt: string | null;
  createdAt: string;
  commissionBps: number;
  serviceFeeBps: number;
  securityDepositPaise: number;
  userId: string;
  name: string | null;
  email: string | null;
  phone: string | null;
};

type D = {
  applications: Application[];
  counts: { total: number; pending: number; active: number; rejected: number; suspended: number };
  depositLiabilityPaise: number;
  pendingCommissionPaise?: number;
};

const KEY = [["franchise"], ["partners"]];
const PENDING = ["applied", "kyc_pending"];

function applicant(a: Application) {
  return a.name || a.email || a.phone || a.code;
}

function contact(a: Application) {
  return [a.email, a.phone].filter(Boolean).join(" · ") || "No contact details";
}

function kycStatus(a: Application) {
  if (a.status === "rejected") return "rejected";
  if (a.kycVerifiedAt || ["active", "suspended"].includes(a.status)) return "verified";
  return "pending";
}

export default function Franchise({ role }: { role: string }) {
  const q = useQuery({ queryKey: ["franchise"], queryFn: () => api<D>("/admin/franchise/applications") });
  const [status, setStatus] = useState("all");
  const [city, setCity] = useState("");
  const canReview = ["hsp_admin", "hsp_finance"].includes(role);
  const applications = q.data?.applications;
  const cities = useMemo(() => {
    const rows = applications ?? [];
    return [...new Set(rows.map((a) => a.city).filter((c): c is string => Boolean(c)))].sort();
  }, [applications]);
  const filtered = useMemo(() => {
    const rows = applications ?? [];
    return rows.filter((a) => {
      const statusOk = status === "all" || (status === "pending" ? PENDING.includes(a.status) : a.status === status);
      const cityOk = !city || a.city === city;
      return statusOk && cityOk;
    });
  }, [applications, status, city]);

  if (q.error) {
    return (
      <div className="space-y-3">
        <PageTitle>Franchise</PageTitle>
        <ErrorText error={q.error} />
        <button className={btnGhost} onClick={() => q.refetch()}>Retry</button>
      </div>
    );
  }
  if (!q.data) return <Loading />;

  const d = q.data;

  return (
    <div className="space-y-6">
      <PageTitle>Franchise</PageTitle>
      <p className="text-sm text-muted">City business franchise applications, KYC review and account status.</p>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Card title="Total applications"><p className="text-2xl font-semibold tabular-nums" data-testid="franchise-total">{d.counts.total}</p></Card>
        <Card title="Pending applications"><p className="text-2xl font-semibold tabular-nums text-warn" data-testid="franchise-pending">{d.counts.pending}</p></Card>
        <Card title="Active franchises"><p className="text-2xl font-semibold tabular-nums text-good" data-testid="franchise-active">{d.counts.active}</p></Card>
        <Card title="Rejected applications"><p className="text-2xl font-semibold tabular-nums text-bad" data-testid="franchise-rejected">{d.counts.rejected}</p></Card>
        <Card title="Suspended franchises"><p className="text-2xl font-semibold tabular-nums text-bad" data-testid="franchise-suspended">{d.counts.suspended}</p></Card>
        <Card title="Security deposit liability"><p className="text-xl font-semibold tabular-nums" data-testid="franchise-deposit-liability">{inr(d.depositLiabilityPaise)}</p></Card>
        {typeof d.pendingCommissionPaise === "number" && (
          <Card title="Pending commission"><p className="text-xl font-semibold tabular-nums" data-testid="franchise-pending-commission">{inr(d.pendingCommissionPaise)}</p></Card>
        )}
      </div>

      <Card title="Application queue" testId="franchise-application-queue" action={
        <div className="flex flex-wrap gap-2">
          <label className="text-xs text-muted">
            Status
            <select aria-label="Filter by status" className={`${input} ml-1 w-auto`} value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="all">All</option>
              <option value="pending">Pending</option>
              <option value="active">Active</option>
              <option value="rejected">Rejected</option>
              <option value="suspended">Suspended</option>
              <option value="terminated">Terminated</option>
            </select>
          </label>
          <label className="text-xs text-muted">
            City
            <select aria-label="Filter by city" className={`${input} ml-1 w-auto`} value={city} onChange={(e) => setCity(e.target.value)}>
              <option value="">All cities</option>
              {cities.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
        </div>
      }>
        {!filtered.length && <p className="text-sm text-muted" data-testid="franchise-empty">No franchise applications match these filters.</p>}
        <div className="space-y-3">
          {filtered.map((a) => <ApplicationRow key={a.id} a={a} canReview={canReview} />)}
        </div>
      </Card>
    </div>
  );
}

function ApplicationRow({ a, canReview }: { a: Application; canReview: boolean }) {
  const [details, setDetails] = useState(false);
  const [reason, setReason] = useState("");
  const verify = useAction(`/admin/partners/${a.id}/verify`, KEY);
  const reject = useAction(`/admin/franchise/applications/${a.id}/reject`, KEY);
  const pending = PENDING.includes(a.status);

  return (
    <section data-testid={`franchise-application-${a.id}`} className="rounded-lg border border-line p-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium">{applicant(a)} <Badge>{a.status}</Badge></p>
          <p className="text-xs text-muted">{a.code} · Franchise · {a.city || "City not supplied"}{a.state ? `, ${a.state}` : ""}</p>
          <p className="text-xs text-muted">{contact(a)}</p>
          <p className="mt-1 text-xs text-muted">Applied {when(a.createdAt)} · KYC <Badge>{kycStatus(a)}</Badge></p>
          {a.status === "rejected" && a.rejectionReason && (
            <p className="mt-1 text-xs text-bad">Rejected: {a.rejectionReason} {a.rejectedAt ? `· ${when(a.rejectedAt)}` : ""}</p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <button className={btnGhost} onClick={() => setDetails(!details)}>{details ? "Hide details" : "View details"}</button>
          {canReview && pending && (
            <button className={btn} disabled={verify.pending || reject.pending} onClick={() => verify.run({}, "KYC verified — franchise activated")}>Verify KYC</button>
          )}
        </div>
      </div>

      {canReview && pending && (
        <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={(e) => {
          e.preventDefault();
          if (!reason.trim()) return;
          reject.run({ reason: reason.trim() }, "Application rejected");
          setReason("");
        }}>
          <Field label="Rejection reason">
            <input aria-label="Rejection reason" className={`${input} w-full sm:w-80`} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Required to reject" />
          </Field>
          <button className={btnGhost} disabled={!reason.trim() || verify.pending || reject.pending}>Reject</button>
        </form>
      )}
      <div className="mt-2 space-y-1">{verify.feedback}{reject.feedback}</div>

      {details && (
        <dl className="mt-3 grid gap-x-6 gap-y-2 rounded-md bg-stone-50 p-3 text-sm sm:grid-cols-2" data-testid={`franchise-details-${a.id}`}>
          <Detail label="Applicant" value={applicant(a)} />
          <Detail label="Contact" value={contact(a)} />
          <Detail label="Programme" value="City business franchise" />
          <Detail label="City / state" value={[a.city, a.state].filter(Boolean).join(", ") || "—"} />
          <Detail label="PAN" value={a.pan || "—"} />
          <Detail label="GSTIN" value={a.gstin || "—"} />
          <Detail label="IFSC" value={a.bankIfsc || "—"} />
          <Detail label="Bank account" value={a.bankAccountLast4 ? `•••• ${a.bankAccountLast4}` : "—"} />
          <Detail label="Agreement" value={a.agreementVersion ? `${a.agreementVersion} · accepted ${when(a.agreementAcceptedAt)}` : "—"} />
          <Detail label="KYC status" value={kycStatus(a)} />
          <Detail label="Commission" value={`${(a.commissionBps / 100).toFixed(1)}%`} />
          <Detail label="Security deposit" value={inr(a.securityDepositPaise)} />
        </dl>
      )}
    </section>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs uppercase text-muted">{label}</dt>
      <dd className="tabular-nums">{value}</dd>
    </div>
  );
}
