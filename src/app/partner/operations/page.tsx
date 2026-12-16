import type { Metadata } from "next";
import Link from "next/link";
import { api } from "@/lib/api";
import { requireRole } from "@/lib/auth/dal";
import { type Role } from "@/lib/auth/token";
import { PortalShell, Stat } from "@/components/portal/PortalShell";
import { Badge, btnCls, btnGhostCls, Card, inputCls, Row } from "@/components/portal/ui";
import { formatINR } from "@/lib/commerce/pricing";
import { dateLabel, first, toQuery } from "@/lib/portalFilters";
import { partnerNav } from "../nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "../partner-pages.module.css";

export const metadata: Metadata = { title: "Franchise business", robots: { index: false } };

type Order = {
  id: string;
  number: string;
  status: string;
  customer: string;
  createdAt: string | Date;
  totalPaise: number;
  netSalesPaise: number;
  collectedPaise: number;
  balancePaise: number;
  commissionStatus: string | null;
  commissionPaise: number;
};

type Overview = {
  partner: {
    code: string;
    status: string;
    type: string;
    city: string | null;
    state: string | null;
    commissionBps: number;
    serviceFeeBps: number;
    kycVerifiedAt: string | Date | null;
  } | null;
  metrics: {
    orders: number;
    activeOrders: number;
    grossSalesPaise: number;
    netSalesPaise: number;
    collectedPaise: number;
    outstandingPaise: number;
    averageOrderPaise: number;
    statusCounts: Record<string, number>;
  };
  recentOrders: Order[];
  territories: { id: string; name: string; district: string; city: string; state: string; status: string }[];
  commissionTotals: Record<string, number>;
  payouts: {
    id: string;
    grossPaise: number;
    tdsPaise: number;
    netPaise: number;
    status: string;
    transferReference: string | null;
    createdAt: string | Date;
  }[];
};

const COMMISSION_STATUSES = ["pending", "earned", "approved", "paid", "reversed"];
const STATUS_TONE = (status: string) => ("cancelled" === status ? "warn" : "good") as "warn" | "good";

export default async function FranchiseOperationsPage({
  searchParams,
}: {
  searchParams: Promise<{ territoryId?: string | string[]; dateFrom?: string | string[]; dateTo?: string | string[] }>;
}) {
  await loadSiteData();
  const user = await requireRole(["franchise"] as Role[], "/partner/operations");
  const { t } = await getT();
  const sp = await searchParams;
  const filters = { territoryId: first(sp.territoryId), dateFrom: first(sp.dateFrom), dateTo: first(sp.dateTo) };
  const data = await api.get<Overview>(`/partner/operations/overview${toQuery(filters)}`);

  if (!data.partner) {
    return (
      <PortalShell title="Business" user={user} nav={partnerNav(t, user.role)}>
        <Card title="No franchise profile">
          <p className={styles.emptyState}>Business reporting is available to approved franchise accounts.</p>
        </Card>
      </PortalShell>
    );
  }

  return (
    <PortalShell title="Business" user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        <Card title="Filter sales" subtitle="Review attributed sales, collections, and payouts across your service areas.">
          <form method="get" className={styles.filterGrid4}>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Service area</span>
              <select name="territoryId" defaultValue={filters.territoryId} className={inputCls}>
                <option value="">All assigned areas</option>
                {data.territories.map((territory) => (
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
              <button className={btnCls}>Apply</button>
              <Link className={btnGhostCls} href="/partner/operations">
                Reset
              </Link>
            </div>
          </form>
        </Card>

        <div className={styles.statGrid4}>
          <Stat label="Attributed orders" value={data.metrics.orders} testId="ops-orders" />
          <Stat label="Net sales" value={formatINR(data.metrics.netSalesPaise)} testId="ops-net-sales" />
          <Stat label="Collected" value={formatINR(data.metrics.collectedPaise)} testId="ops-collected" />
          <Stat label="Outstanding" value={formatINR(data.metrics.outstandingPaise)} testId="ops-outstanding" />
        </div>

        <div className={styles.twoColEqual}>
          <Card title="Commission position">
            <dl data-testid="ops-commission-totals">
              {COMMISSION_STATUSES.map((status) => (
                <Row key={status} label={status} value={formatINR(data.commissionTotals[status] ?? 0)} />
              ))}
            </dl>
            <Link className={styles.clearLink} href="/partner/commissions">
              View commission ledger →
            </Link>
          </Card>

          <Card title="Franchise profile">
            <dl>
              <Row label="Code" value={data.partner.code} />
              <Row label="Status" value={<Badge tone={data.partner.status === "active" ? "good" : "warn"}>{data.partner.status}</Badge>} />
              <Row label="Area" value={[data.partner.city, data.partner.state].filter(Boolean).join(", ") || "—"} />
              <Row
                label="Commission rate"
                value={`${(data.partner.commissionBps / 100).toFixed(1)}% + ${(data.partner.serviceFeeBps / 100).toFixed(1)}% service fee`}
              />
              <Row label="KYC" value={data.partner.kycVerifiedAt ? "Verified" : "Pending"} />
            </dl>
          </Card>
        </div>

        <Card title="Recent attributed orders">
          {data.recentOrders.length === 0 ? (
            <p data-testid="ops-orders-empty" className={styles.emptyState}>
              No orders match these filters yet.
            </p>
          ) : (
            <div className={styles.tableWrap}>
              <table data-testid="ops-recent-orders" className={styles.table}>
                <thead>
                  <tr>
                    <th>Order</th>
                    <th>Customer</th>
                    <th>Status</th>
                    <th className={styles.num}>Net sales</th>
                    <th>Commission</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recentOrders.map((order) => (
                    <tr key={order.id}>
                      <td>
                        <Link href={`/partner/orders/${encodeURIComponent(order.number)}`}>
                          <strong>{order.number}</strong>
                        </Link>
                      </td>
                      <td>{order.customer}</td>
                      <td>
                        <Badge tone={STATUS_TONE(order.status)}>{order.status.replaceAll("_", " ")}</Badge>
                      </td>
                      <td className={styles.num}>{formatINR(order.netSalesPaise)}</td>
                      <td>{order.commissionStatus ? <Badge>{order.commissionStatus}</Badge> : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Link className={styles.clearLink} href={`/partner/orders${toQuery(filters)}`}>
            All attributed orders →
          </Link>
        </Card>

        <div className={styles.twoColEqual}>
          <Card title="Assigned service areas">
            {data.territories.length === 0 ? (
              <p className={styles.emptyState}>No territories assigned yet.</p>
            ) : (
              <ul data-testid="ops-territories" className={styles.itemList}>
                {data.territories.map((territory) => (
                  <li key={territory.id} className={styles.itemRow}>
                    <div className={styles.itemMain}>
                      <span className={styles.itemTitle}>{territory.name}</span>
                      <span className={styles.itemMeta}>
                        {territory.city}, {territory.district}
                      </span>
                    </div>
                    <Badge tone={territory.status === "active" ? "good" : "warn"}>{territory.status}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card title="Recent payouts">
            {data.payouts.length === 0 ? (
              <p className={styles.emptyState}>No payouts have been raised yet.</p>
            ) : (
              <ul data-testid="ops-payouts" className={styles.itemList}>
                {data.payouts.map((payout) => (
                  <li key={payout.id} className={styles.itemRow}>
                    <div className={styles.itemMain}>
                      <span className={styles.itemTitle}>{dateLabel(payout.createdAt)}</span>
                      <span className={styles.itemMeta}>{payout.transferReference ?? "reference pending"}</span>
                    </div>
                    <div className={styles.itemBadges}>
                      <strong>{formatINR(payout.netPaise)}</strong>
                      <Badge>{payout.status}</Badge>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            <p className={styles.note}>Payouts are raised and approved only by HSP finance.</p>
          </Card>
        </div>
      </div>
    </PortalShell>
  );
}
