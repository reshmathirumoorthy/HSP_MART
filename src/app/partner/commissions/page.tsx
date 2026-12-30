import type { Metadata } from "next";
import Link from "next/link";
import { api } from "@/lib/api";
import { requireRole } from "@/lib/auth/dal";
import { type Role } from "@/lib/auth/token";
import { PortalShell } from "@/components/portal/PortalShell";
import { Badge, btnCls, Card, inputCls, Row } from "@/components/portal/ui";
import { formatINR } from "@/lib/commerce/pricing";
import { dateLabel, first, toQuery } from "@/lib/portalFilters";
import { partnerNav } from "../nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "../partner-pages.module.css";

export const metadata: Metadata = { title: "Commission ledger", robots: { index: false } };

type CommissionRow = {
  id: string;
  orderId: string;
  orderNumber: string | null;
  customer: string | null;
  orderStatus: string | null;
  partnerCode: string | null;
  rateBps: number;
  eligibleBasePaise: number;
  amountPaise: number;
  deductionsPaise: number;
  netPaise: number;
  status: string;
  payoutStatus: string | null;
  transferReference: string | null;
  createdAt: string | Date;
};

type LedgerData = {
  partner: { code: string; status: string } | null;
  totals: Record<string, number>;
  filteredTotals: Record<string, number>;
  rows: CommissionRow[];
};
type TerritoryData = { territories: { id: string; name: string; city: string }[] };

const STATUSES = ["pending", "earned", "approved", "paid", "reversed"];

export default async function FranchiseCommissionsPage({
  searchParams,
}: {
  searchParams: Promise<{
    status?: string | string[];
    territoryId?: string | string[];
    dateFrom?: string | string[];
    dateTo?: string | string[];
    orderNumber?: string | string[];
  }>;
}) {
  await loadSiteData();
  const user = await requireRole(["franchise"] as Role[], "/partner/commissions");
  const { t } = await getT();
  const sp = await searchParams;
  const filters = {
    status: first(sp.status),
    territoryId: first(sp.territoryId),
    dateFrom: first(sp.dateFrom),
    dateTo: first(sp.dateTo),
    orderNumber: first(sp.orderNumber),
  };
  const [data, territoryData] = await Promise.all([
    api.get<LedgerData>(`/partner/operations/commissions${toQuery(filters)}`),
    api.get<TerritoryData>("/partner/operations/overview"),
  ]);

  return (
    <PortalShell title="Commission ledger" user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        <Card title="Filter ledger" subtitle="Narrow accrued commissions by status, assigned area, date window, or order number.">
          <form method="get" className={styles.filterGrid5}>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Status</span>
              <select name="status" defaultValue={filters.status} className={inputCls}>
                <option value="">All statuses</option>
                {STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
            </label>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Service area</span>
              <select name="territoryId" defaultValue={filters.territoryId} className={inputCls}>
                <option value="">All assigned areas</option>
                {territoryData.territories.map((territory) => (
                  <option key={territory.id} value={territory.id}>
                    {territory.name} · {territory.city}
                  </option>
                ))}
              </select>
            </label>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>From</span>
              <input type="date" name="dateFrom" defaultValue={filters.dateFrom} className={inputCls} />
            </label>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>To</span>
              <input type="date" name="dateTo" defaultValue={filters.dateTo} className={inputCls} />
            </label>
            <div className={styles.filterActions}>
              <input
                name="orderNumber"
                aria-label="Order number"
                placeholder="Order number"
                defaultValue={filters.orderNumber}
                className={inputCls}
                style={{ flex: 1 }}
              />
              <button className={btnCls}>Go</button>
            </div>
          </form>
          <Link className={styles.clearLink} href="/partner/commissions">
            Clear filters
          </Link>
        </Card>

        <div className={styles.statGrid5}>
          {STATUSES.map((status) => (
            <div key={status} className={styles.miniStat}>
              <p className={styles.miniStatLabel}>{status}</p>
              <p data-testid={`commission-total-${status}`} className={styles.miniStatValue}>
                {formatINR(data.totals[status] ?? 0)}
              </p>
              <p className={styles.miniStatSub}>Filtered: {formatINR(data.filteredTotals[status] ?? 0)}</p>
            </div>
          ))}
        </div>

        {data.rows.length === 0 ? (
          <Card title="No ledger entries">
            <p data-testid="franchise-commissions-empty" className={styles.emptyState}>
              No commission entries match these filters. Commission is recorded when an attributed order is confirmed
              and changes through HSP finance and fulfilment workflows.
            </p>
          </Card>
        ) : (
          <div className={styles.tableCard}>
            <table data-testid="franchise-commissions-table" className={styles.table}>
              <thead>
                <tr>
                  <th>Order</th>
                  <th>Customer</th>
                  <th>Status</th>
                  <th className={styles.num}>Rate</th>
                  <th className={styles.num}>Base</th>
                  <th className={styles.num}>Deduction</th>
                  <th className={styles.num}>Net</th>
                  <th>Payout</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((row) => (
                  <tr key={row.id}>
                    <td>
                      {row.orderNumber ? (
                        <Link href={`/partner/orders/${encodeURIComponent(row.orderNumber)}`}>
                          <strong>{row.orderNumber}</strong>
                        </Link>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>{row.customer ?? "—"}</td>
                    <td>
                      <Badge tone={row.status === "reversed" ? "warn" : "good"}>{row.status}</Badge>
                    </td>
                    <td className={styles.num}>{(row.rateBps / 100).toFixed(1)}%</td>
                    <td className={styles.num}>{formatINR(row.eligibleBasePaise)}</td>
                    <td className={styles.num}>− {formatINR(row.deductionsPaise)}</td>
                    <td className={styles.num}><strong>{formatINR(row.netPaise)}</strong></td>
                    <td>{row.payoutStatus ? <Badge>{row.payoutStatus}</Badge> : "—"}</td>
                    <td style={{ whiteSpace: "nowrap" }}>{dateLabel(row.createdAt)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <Card title="How this ledger works">
          <dl>
            <Row label="Eligible base" value="Order subtotal on record at accrual; renewal contracts use their recorded renewal rate." />
            <Row label="Deductions" value="Credit-note adjustments applied by HSP to the commissioned base." />
            <Row label="Payouts" value="Raised and approved only by HSP finance after KYC and the returns window." />
            <Row label="History" value="Every status change is a new row; this view shows the latest state per order." />
          </dl>
        </Card>
      </div>
    </PortalShell>
  );
}
