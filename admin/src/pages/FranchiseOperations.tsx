import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api, inr, when } from "../api";
import { Badge, btnGhost, Card, ErrorText, input, Loading, PageTitle, Table } from "../ui";

type Metrics = {
  orders: number; activeOrders: number; grossSalesPaise: number; netSalesPaise: number;
  collectedPaise: number; outstandingPaise: number; averageOrderPaise: number;
  statusCounts: Record<string, number>;
};
type PartnerRow = {
  id: string; code: string; status: string; city: string | null; state: string | null;
  ownerName: string | null; ownerEmail: string | null; metrics: Metrics;
  commissionTotals: Record<string, number>;
};
type Overview = { metrics: Metrics; partners: PartnerRow[]; partner: { id: string; code: string } | null };
type OrderRow = {
  id: string; number: string; status: string; customer: string; partnerCode: string; createdAt: string;
  totalPaise: number; netSalesPaise: number; collectedPaise: number; balancePaise: number;
  commissionStatus: string | null; commissionPaise: number;
};
type CommissionRow = {
  id: string; orderNumber: string | null; customer: string | null; partnerCode: string | null;
  status: string; rateBps: number; amountPaise: number; deductionsPaise: number; netPaise: number;
  payoutStatus: string | null; createdAt: string;
};
type TerritoryRow = { id: string; name: string; city: string; district: string; state: string; status: string; partnerCode: string | null };

const ORDER_STATUSES = ["", "confirmed", "awaiting_artwork", "production_approved", "po_issued", "dispatched", "delivered", "closed", "cancelled"];
const COMMISSION_STATUSES = ["", "pending", "earned", "approved", "paid", "reversed"];
const COMMISSION_KEYS = ["pending", "earned", "approved", "paid", "reversed"];

const qs = (params: Record<string, string>): string => {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) query.set(key, value);
  const encoded = query.toString();
  return encoded ? `?${encoded}` : "";
};

export default function FranchiseOperations() {
  const [partnerId, setPartnerId] = useState("");
  const [territoryId, setTerritoryId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [status, setStatus] = useState("");
  const [commissionStatus, setCommissionStatus] = useState("");
  const [search, setSearch] = useState("");

  const base = { partnerId, territoryId, dateFrom, dateTo };
  const options = useQuery({
    queryKey: ["franchise-operations-options"],
    queryFn: () => Promise.all([
      api<Overview>("/admin/franchise-operations/overview"),
      api<{ territories: TerritoryRow[] }>("/admin/franchise/territories"),
    ]),
  });
  const summary = useQuery({
    queryKey: ["franchise-operations-overview", base],
    queryFn: () => api<Overview>(`/admin/franchise-operations/overview${qs(base)}`),
  });
  const orders = useQuery({
    queryKey: ["franchise-operations-orders", base, status, search],
    queryFn: () => api<{ orders: OrderRow[] }>(`/admin/franchise-operations/orders${qs({ ...base, status, search })}`),
  });
  const ledger = useQuery({
    queryKey: ["franchise-operations-commissions", base, commissionStatus, search],
    queryFn: () => api<{ rows: CommissionRow[]; totals: Record<string, number> }>(
      `/admin/franchise-operations/commissions${qs({ ...base, status: commissionStatus, orderNumber: search })}`),
  });

  const errors = [options.error, summary.error, orders.error, ledger.error].filter(Boolean);
  if (errors.length) {
    return (
      <div className="space-y-4" data-testid="franchise-ops-error">
        <PageTitle>Franchise operations</PageTitle>
        {errors.map((error, i) => <ErrorText key={i} error={error} />)}
        <button className={btnGhost} data-testid="franchise-ops-retry" onClick={() => {
          void options.refetch(); void summary.refetch(); void orders.refetch(); void ledger.refetch();
        }}>Try again</button>
      </div>
    );
  }
  if (options.isLoading || summary.isLoading || orders.isLoading || ledger.isLoading) {
    return <div data-testid="franchise-ops-loading"><Loading /></div>;
  }

  const partners = options.data?.[0].partners ?? [];
  const territories = options.data?.[1].territories ?? [];
  const metrics = summary.data?.metrics;
  const partnerRows = summary.data?.partners ?? [];
  const orderRows = orders.data?.orders ?? [];
  const ledgerRows = ledger.data?.rows ?? [];

  return (
    <div className="space-y-6">
      <PageTitle>Franchise operations</PageTitle>
      <p className="text-sm text-muted">
        Read-only sales, attribution and commission review. Approvals and payouts stay in the existing
        {" "}<Link className="underline" to="/payouts">Payouts</Link> workflow.
      </p>

      <Card title="Filters" testId="franchise-ops-filters">
        <div className="grid gap-3 md:grid-cols-6">
          <label className="block text-sm">
            <span className="mb-1 block text-muted">Franchise</span>
            <select className={`${input} w-auto`} value={partnerId} onChange={(e) => setPartnerId(e.target.value)}>
              <option value="">All franchises</option>
              {partners.map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
            </select>
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">Territory</span>
            <select className={`${input} w-auto`} value={territoryId} onChange={(e) => setTerritoryId(e.target.value)}>
              <option value="">All territories</option>
              {territories.map((t) => <option key={t.id} value={t.id}>{t.name} · {t.city}</option>)}
            </select>
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">Order status</span>
            <select className={`${input} w-auto`} value={status} onChange={(e) => setStatus(e.target.value)}>
              {ORDER_STATUSES.map((s) => <option key={s} value={s}>{s ? s.replaceAll("_", " ") : "All statuses"}</option>)}
            </select>
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">Commission status</span>
            <select className={`${input} w-auto`} value={commissionStatus} onChange={(e) => setCommissionStatus(e.target.value)}>
              {COMMISSION_STATUSES.map((s) => <option key={s} value={s}>{s || "All statuses"}</option>)}
            </select>
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">From</span>
            <input type="date" className={input} value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">To</span>
            <input type="date" className={input} value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          </label>
        </div>
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <label className="block text-sm">
            <span className="mb-1 block text-muted">Order number / customer</span>
            <input className={input} placeholder="Filter orders and ledger" value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
          <button className={btnGhost} onClick={() => {
            setPartnerId(""); setTerritoryId(""); setDateFrom(""); setDateTo("");
            setStatus(""); setCommissionStatus(""); setSearch("");
          }}>Clear filters</button>
        </div>
      </Card>

      {metrics && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" data-testid="franchise-ops-metrics">
          <Card title="Attributed orders"><p className="text-2xl font-semibold tabular-nums">{metrics.orders}</p></Card>
          <Card title="Net sales"><p className="text-2xl font-semibold tabular-nums">{inr(metrics.netSalesPaise)}</p></Card>
          <Card title="Collected"><p className="text-2xl font-semibold tabular-nums">{inr(metrics.collectedPaise)}</p></Card>
          <Card title="Outstanding"><p className="text-2xl font-semibold tabular-nums">{inr(metrics.outstandingPaise)}</p></Card>
        </div>
      )}

      <Card title="Franchise performance" testId="franchise-ops-partners">
        <Table testId="franchise-ops-partner-table" head={["Franchise", "Owner", "Status", "Orders", "Net sales", "Commission due"]} empty={!partnerRows.length}>
          {partnerRows.map((p) => (
            <tr key={p.id}>
              <td className="px-3 py-2">{p.code}<span className="block text-xs text-muted">{[p.city, p.state].filter(Boolean).join(", ")}</span></td>
              <td className="px-3">{p.ownerName ?? "—"}<span className="block text-xs text-muted">{p.ownerEmail ?? ""}</span></td>
              <td className="px-3"><Badge>{p.status}</Badge></td>
              <td className="px-3 tabular-nums">{p.metrics.orders}</td>
              <td className="px-3 text-right tabular-nums">{inr(p.metrics.netSalesPaise)}</td>
              <td className="px-3 text-right tabular-nums">{inr(p.commissionTotals.earned + p.commissionTotals.approved)}</td>
            </tr>
          ))}
        </Table>
      </Card>

      <Card title="Attributed order review" testId="franchise-ops-orders">
        <Table testId="franchise-ops-order-table" head={["Order", "Franchise", "Customer", "Status", "Net sales", "Commission", "Placed"]} empty={!orderRows.length}>
          {orderRows.map((o) => (
            <tr key={o.id}>
              <td className="px-3 py-2"><Link className="underline" to={`/orders/${o.number}`}>{o.number}</Link></td>
              <td className="px-3">{o.partnerCode}</td>
              <td className="px-3">{o.customer}</td>
              <td className="px-3"><Badge>{o.status}</Badge></td>
              <td className="px-3 text-right tabular-nums">{inr(o.netSalesPaise)}</td>
              <td className="px-3">{o.commissionStatus ? <Badge>{o.commissionStatus}</Badge> : "—"}</td>
              <td className="whitespace-nowrap px-3">{when(o.createdAt)}</td>
            </tr>
          ))}
        </Table>
      </Card>

      <Card title="Commission review" testId="franchise-ops-commissions">
        <div className="mb-3 flex flex-wrap gap-4 text-xs text-muted" data-testid="franchise-ops-commission-totals">
          {COMMISSION_KEYS.map((key) => (
            <span key={key}>{key}: <strong className="tabular-nums">{inr(ledger.data?.totals[key] ?? 0)}</strong></span>
          ))}
        </div>
        <Table testId="franchise-ops-commission-table" head={["Order", "Franchise", "Status", "Rate", "Gross", "Deduction", "Net", "Payout", "Updated"]} empty={!ledgerRows.length}>
          {ledgerRows.map((row) => (
            <tr key={row.id}>
              <td className="px-3 py-2">{row.orderNumber ? <Link className="underline" to={`/orders/${row.orderNumber}`}>{row.orderNumber}</Link> : "—"}</td>
              <td className="px-3">{row.partnerCode ?? "—"}</td>
              <td className="px-3"><Badge>{row.status}</Badge></td>
              <td className="px-3 tabular-nums">{(row.rateBps / 100).toFixed(1)}%</td>
              <td className="px-3 text-right tabular-nums">{inr(row.amountPaise)}</td>
              <td className="px-3 text-right tabular-nums">− {inr(row.deductionsPaise)}</td>
              <td className="px-3 text-right tabular-nums">{inr(row.netPaise)}</td>
              <td className="px-3">{row.payoutStatus ? <Badge>{row.payoutStatus}</Badge> : "—"}</td>
              <td className="whitespace-nowrap px-3">{when(row.createdAt)}</td>
            </tr>
          ))}
        </Table>
      </Card>
    </div>
  );
}
