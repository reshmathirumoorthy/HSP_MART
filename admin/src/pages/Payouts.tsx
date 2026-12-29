import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, inr, when } from "../api";
import { Badge, btnGhost, Card, ErrorText, ExportLink, Loading, PageTitle, useAction } from "../ui";

type D = {
  tdsBps: number;
  due: { partnerId: string; code: string; amountPaise: number }[];
  payouts: { id: string; code: string; grossPaise: number; tdsPaise: number; netPaise: number; bankDestination: string; transferReference: string | null; status: string; requestedBy: string; createdAt: string }[];
};
type ReviewRow = {
  id: string;
  partnerId: string;
  orderId: string;
  orderNumber: string;
  partnerCode: string;
  partnerType: string;
  customerName: string;
  customerEmail: string;
  amountPaise: number;
  deductionsPaise: number;
  status: string;
  note: string | null;
  createdAt: string;
  reviewAction?: string | null;
  reviewedAt?: string | null;
  reviewedBy?: string | null;
};
type PartnerRow = {
  id: string;
  code: string;
  type: string;
  status: string;
  gstin?: string | null;
  gstinVerificationStatus?: string | null;
  gstinVerifiedAt?: string | null;
  gstinVerificationNote?: string | null;
  email?: string | null;
  name?: string | null;
};
const KEY = [["payouts"], ["partners"], ["self-referral-reviews"]];

export default function Payouts({ role, userId }: { role: string; userId: string }) {
  const [notice, setNotice] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["payouts"], queryFn: () => api<D>("/admin/payouts") });
  if (q.error) return <ErrorText error={q.error} />;
  if (!q.data) return <Loading />;
  const d = q.data;
  const finance = ["hsp_admin", "hsp_finance"].includes(role);
  return (
    <div className="space-y-6">
      <PageTitle>Partner payouts</PageTitle>
      {notice && <p role="status" className="rounded-md bg-green-50 px-3 py-2 text-sm text-good">{notice}</p>}
      <p className="text-sm text-muted">TDS withheld at {(d.tdsBps / 100).toFixed(2)}% (confirm against the Income-tax Act, 2025 s.393). Payouts need a second finance/admin approver.</p>
      <div className="flex flex-wrap gap-2">
        <ExportLink kind="payouts">Payouts CSV</ExportLink>
        <ExportLink kind="commissions">Commission ledger CSV</ExportLink>
        <ExportLink kind="sales">Sales register CSV</ExportLink>
        <ExportLink kind="credit_notes">Credit notes CSV</ExportLink>
        {finance && <ExportLink kind="tally">Tally vouchers (XML)</ExportLink>}
      </div>
      <div className="grid gap-6 md:grid-cols-2">
        <Card title="Approved commission due">
          <ul className="divide-y divide-line text-sm">
            {d.due.map((x) => <DueRow key={x.partnerId} x={x} canRaise={finance} onRaised={setNotice} />)}
            {!d.due.length && <li className="py-2 text-muted">Nothing due.</li>}
          </ul>
        </Card>
        <Card title="Payouts">
          <ul data-testid="payout-list" className="divide-y divide-line text-sm">
            {d.payouts.map((p) => <PayoutRow key={p.id} p={p} canApprove={finance && p.requestedBy !== userId} />)}
            {!d.payouts.length && <li className="py-2 text-muted">No payouts yet.</li>}
          </ul>
        </Card>
      </div>
      {finance && <SelfReferralReviews canReview={finance} />}
      {finance && <ResellerGstinReviews />}
    </div>
  );
}

function DueRow({ x, canRaise, onRaised }: { x: D["due"][number]; canRaise: boolean; onRaised: (m: string) => void }) {
  const qc = useQueryClient();
  const raise = useMutation({
    mutationFn: () => api(`/admin/partners/${x.partnerId}/payouts`, {}),
    onSuccess: () => { onRaised(`Payout raised for ${x.code} — awaiting second approval`); KEY.forEach((queryKey) => qc.invalidateQueries({ queryKey })); },
  });
  return (
    <li data-testid={`due-${x.code}`} className="py-2">
      <div className="flex items-center justify-between gap-2">
        <span>{x.code} — {inr(x.amountPaise)}</span>
        {canRaise && <button className={btnGhost} disabled={raise.isPending} onClick={() => raise.mutate()}>Raise payout</button>}
      </div>
      <ErrorText error={raise.error} />
    </li>
  );
}

function PayoutRow({ p, canApprove }: { p: D["payouts"][number]; canApprove: boolean }) {
  const approve = useAction(`/admin/payouts/${p.id}/approve`, KEY);
  return (
    <li className="py-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="tabular-nums">{p.code} — gross {inr(p.grossPaise)} — TDS {inr(p.tdsPaise)} — net {inr(p.netPaise)} — {p.bankDestination} {p.transferReference && <code className="text-xs">{p.transferReference}</code>}<span className="block text-xs text-muted">{when(p.createdAt)}</span></span>
        <span className="flex items-center gap-2">
          <Badge>{p.status}</Badge>
          {p.status === "requested" && canApprove && <button className={btnGhost} onClick={() => approve.run({}, "Payout approved and transferred")}>Approve & transfer</button>}
          {p.status === "requested" && !canApprove && <span className="text-xs text-muted">needs another approver</span>}
        </span>
      </div>
      {approve.feedback}
    </li>
  );
}

function SelfReferralReviews({ canReview }: { canReview: boolean }) {
  const qc = useQueryClient();
  const [notes, setNotes] = useState<Record<string, string>>({});
  const q = useQuery({ queryKey: ["self-referral-reviews"], queryFn: () => api<{ reviews: ReviewRow[] }>("/admin/commissions/self-referral-reviews") });
  const decide = useMutation({
    mutationFn: ({ orderId, decision, note }: { orderId: string; decision: "confirm_self_referral" | "release_commission"; note: string }) =>
      api(`/admin/commissions/self-referral-reviews/${orderId}`, { decision, note }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["self-referral-reviews"] }); qc.invalidateQueries({ queryKey: ["payouts"] }); },
  });
  if (q.error) return <Card title="Self-referral commission reviews"><ErrorText error={q.error} /></Card>;
  if (!q.data) return <Card title="Self-referral commission reviews"><Loading /></Card>;
  const rows = q.data.reviews;
  return (
    <Card title="Self-referral commission reviews">
      <p className="mb-3 text-sm text-muted">Ambiguous domain-only matches are held as <code>under_review</code> and cannot be paid until an authorized finance/admin decision is recorded. Exact self-referrals are blocked automatically and do not create payable commission.</p>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead><tr className="border-b border-line text-left text-muted"><th className="py-2 pr-3">Order</th><th className="py-2 pr-3">Partner</th><th className="py-2 pr-3">Customer</th><th className="py-2 pr-3">Amount</th><th className="py-2 pr-3">Signal / reason</th><th className="py-2 pr-3">Status</th><th className="py-2 pr-3">Review</th><th className="py-2">Action</th></tr></thead>
          <tbody className="divide-y divide-line">
            {rows.map((r) => {
              const pending = r.status === "under_review";
              const ambiguous = pending || (r.note || "").toLowerCase().includes("ambiguous");
              return (
                <tr key={r.id} data-testid={`self-referral-${r.orderNumber}`}>
                  <td className="py-2 pr-3">{r.orderNumber}<div className="text-xs text-muted">{when(r.createdAt)}</div></td>
                  <td className="py-2 pr-3">{r.partnerCode}<div className="text-xs text-muted">{r.partnerType}</div></td>
                  <td className="py-2 pr-3">{r.customerName}<div className="text-xs text-muted">{r.customerEmail}</div></td>
                  <td className="py-2 pr-3 tabular-nums">{inr(r.amountPaise - (r.deductionsPaise || 0))}</td>
                  <td className="py-2 pr-3"><div>{r.note || "—"}</div><div className="text-xs text-muted">{ambiguous ? "Ambiguous domain-only match (needs review)" : "Confirmed/self-referral signal"}</div></td>
                  <td className="py-2 pr-3"><Badge>{r.status}</Badge></td>
                  <td className="py-2 pr-3 text-xs text-muted">{r.reviewedBy ? <><div>{r.reviewedBy}</div><div>{r.reviewAction}</div><div>{r.reviewedAt ? when(r.reviewedAt) : ""}</div></> : "—"}</td>
                  <td className="py-2">
                    {pending && canReview ? (
                      <div className="space-y-2">
                        <input className="w-full rounded border border-line px-2 py-1 text-xs" placeholder="Reason / decision note (required)" value={notes[r.orderId] || ""} onChange={(e) => setNotes((n) => ({ ...n, [r.orderId]: e.target.value }))} />
                        <div className="flex gap-2">
                          <button className={btnGhost} disabled={decide.isPending || !(notes[r.orderId] || "").trim()} onClick={() => decide.mutate({ orderId: r.orderId, decision: "confirm_self_referral", note: notes[r.orderId] || "" })}>Confirm self-referral</button>
                          <button className={btnGhost} disabled={decide.isPending || !(notes[r.orderId] || "").trim()} onClick={() => decide.mutate({ orderId: r.orderId, decision: "release_commission", note: notes[r.orderId] || "" })}>Release commission</button>
                        </div>
                      </div>
                    ) : <span className="text-xs text-muted">{pending ? "Finance/admin review required" : "Decided"}</span>}
                  </td>
                </tr>
              );
            })}
            {!rows.length && <tr><td className="py-3 text-muted" colSpan={8}>No self-referral commission reviews.</td></tr>}
          </tbody>
        </table>
      </div>
      <ErrorText error={decide.error} />
    </Card>
  );
}

function ResellerGstinReviews() {
  const qc = useQueryClient();
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [evidence, setEvidence] = useState<Record<string, string>>({});
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const q = useQuery({ queryKey: ["partners"], queryFn: () => api<{ partners: PartnerRow[] }>("/admin/partners") });
  const review = useMutation({
    mutationFn: ({ partnerId, approve, note, ev, checkedSource }: { partnerId: string; approve: boolean; note: string; ev: string; checkedSource: boolean }) =>
      api(`/admin/partners/${partnerId}/gstin-review`, { approve, note, evidence: ev, checkedAuthoritativeSource: checkedSource }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["partners"] }); qc.invalidateQueries({ queryKey: ["self-referral-reviews"] }); },
  });
  if (q.error) return <Card title="Reseller GSTIN verification"><ErrorText error={q.error} /></Card>;
  if (!q.data) return <Card title="Reseller GSTIN verification"><Loading /></Card>;
  const rows = q.data.partners.filter((p) => p.type === "reseller");
  return (
    <Card title="Reseller GSTIN verification (manual review)">
      <p className="mb-3 text-sm text-muted">No authoritative GST API integration is configured. Finance/admin must check the GSTIN against an authoritative source (e.g. GST portal) and record evidence/reference before approving. Approval does not happen automatically.</p>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead><tr className="border-b border-line text-left text-muted"><th className="py-2 pr-3">Partner</th><th className="py-2 pr-3">GSTIN</th><th className="py-2 pr-3">Status</th><th className="py-2 pr-3">Review note</th><th className="py-2">Action</th></tr></thead>
          <tbody className="divide-y divide-line">
            {rows.map((p) => {
              const pending = p.gstinVerificationStatus === "pending_verification" || p.gstinVerificationStatus === "missing";
              return (
                <tr key={p.id}>
                  <td className="py-2 pr-3">{p.code}<div className="text-xs text-muted">{p.email || ""}</div></td>
                  <td className="py-2 pr-3 font-mono text-xs">{p.gstin || "—"}</td>
                  <td className="py-2 pr-3"><Badge>{p.gstinVerificationStatus || "unknown"}</Badge>{p.gstinVerifiedAt && <div className="text-xs text-muted">{when(p.gstinVerifiedAt)}</div>}</td>
                  <td className="py-2 pr-3 text-xs text-muted">{p.gstinVerificationNote || "—"}</td>
                  <td className="py-2">
                    {pending ? (
                      <div className="space-y-2">
                        <input className="w-full rounded border border-line px-2 py-1 text-xs" placeholder="Reason / note" value={notes[p.id] || ""} onChange={(e) => setNotes((n) => ({ ...n, [p.id]: e.target.value }))} />
                        <input className="w-full rounded border border-line px-2 py-1 text-xs" placeholder="Evidence/reference (GST portal ref, screenshot note)" value={evidence[p.id] || ""} onChange={(e) => setEvidence((n) => ({ ...n, [p.id]: e.target.value }))} />
                        <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={!!checked[p.id]} onChange={(e) => setChecked((n) => ({ ...n, [p.id]: e.target.checked }))} /> I checked this GSTIN against an authoritative GST source.</label>
                        <div className="flex gap-2">
                          <button className={btnGhost} disabled={review.isPending} onClick={() => review.mutate({ partnerId: p.id, approve: true, note: notes[p.id] || "", ev: evidence[p.id] || "", checkedSource: !!checked[p.id] })}>Verify GSTIN</button>
                          <button className={btnGhost} disabled={review.isPending} onClick={() => review.mutate({ partnerId: p.id, approve: false, note: notes[p.id] || "", ev: evidence[p.id] || "", checkedSource: false })}>Reject</button>
                        </div>
                      </div>
                    ) : <span className="text-xs text-muted">No pending action</span>}
                  </td>
                </tr>
              );
            })}
            {!rows.length && <tr><td className="py-3 text-muted" colSpan={5}>No reseller partners.</td></tr>}
          </tbody>
        </table>
      </div>
      <ErrorText error={review.error} />
    </Card>
  );
}
