import type { Metadata } from "next";
import Link from "next/link";
import { api } from "@/lib/api";
import { requireRole } from "@/lib/auth/dal";
import { type Role } from "@/lib/auth/token";
import { PortalShell } from "@/components/portal/PortalShell";
import { Badge, btnCls, Card, inputCls } from "@/components/portal/ui";
import { formatINR } from "@/lib/commerce/pricing";
import { dateLabel, first, toQuery } from "@/lib/portalFilters";
import { partnerNav } from "../nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "../partner-pages.module.css";

export const metadata: Metadata = { title: "Attributed orders", robots: { index: false } };

type Order = {
  id: string;
  number: string;
  status: string;
  source: string;
  channel: string | null;
  customer: string;
  customerEmail: string;
  partnerCode: string;
  createdAt: string | Date;
  deliveredAt: string | Date | null;
  totalPaise: number;
  netSalesPaise: number;
  collectedPaise: number;
  balancePaise: number;
  commissionStatus: string | null;
  commissionPaise: number;
};

type ListData = { partner: { code: string; status: string } | null; orders: Order[] };
type TerritoryData = { territories: { id: string; name: string; city: string }[] };

const STATUSES = ["confirmed", "awaiting_artwork", "production_approved", "po_issued", "dispatched", "delivered", "closed", "cancelled"];

export default async function FranchiseOrdersPage({
  searchParams,
}: {
  searchParams: Promise<{
    status?: string | string[];
    territoryId?: string | string[];
    dateFrom?: string | string[];
    dateTo?: string | string[];
    search?: string | string[];
  }>;
}) {
  await loadSiteData();
  const user = await requireRole(["franchise"] as Role[], "/partner/orders");
  const { t } = await getT();
  const sp = await searchParams;
  const filters = {
    status: first(sp.status),
    territoryId: first(sp.territoryId),
    dateFrom: first(sp.dateFrom),
    dateTo: first(sp.dateTo),
    search: first(sp.search),
  };
  const [data, territoryData] = await Promise.all([
    api.get<ListData>(`/partner/operations/orders${toQuery(filters)}`),
    api.get<TerritoryData>("/partner/operations/overview"),
  ]);

  return (
    <PortalShell title="Attributed orders" user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        <Card title="Find an order" subtitle="Filter attributed franchise orders by status, service area, date range, or customer.">
          <form method="get" className={styles.filterGrid5}>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Status</span>
              <select name="status" defaultValue={filters.status} className={inputCls}>
                <option value="">All statuses</option>
                {STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {status.replaceAll("_", " ")}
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
                name="search"
                aria-label="Search orders"
                placeholder="Order or customer"
                defaultValue={filters.search}
                className={inputCls}
                style={{ flex: 1 }}
              />
              <button className={btnCls}>Go</button>
            </div>
          </form>
          <Link className={styles.clearLink} href="/partner/orders">
            Clear filters
          </Link>
        </Card>

        {data.orders.length === 0 ? (
          <Card title="No orders">
            <p data-testid="franchise-orders-empty" className={styles.emptyState}>
              No attributed orders match these filters. Orders are attributed to this franchise by lead protection, an
              active contract, or direct assignment.
            </p>
          </Card>
        ) : (
          <div className={styles.tableCard}>
            <table data-testid="franchise-orders-table" className={styles.table}>
              <thead>
                <tr>
                  <th>Order</th>
                  <th>Customer</th>
                  <th>Status</th>
                  <th>Placed</th>
                  <th className={styles.num}>Order value</th>
                  <th className={styles.num}>Net sales</th>
                  <th>Commission</th>
                </tr>
              </thead>
              <tbody>
                {data.orders.map((order) => (
                  <tr key={order.id}>
                    <td>
                      <Link href={`/partner/orders/${encodeURIComponent(order.number)}`}>
                        <strong>{order.number}</strong>
                      </Link>
                      <span className={styles.cellSub}>{order.channel ?? order.source}</span>
                    </td>
                    <td>
                      {order.customer}
                      <span className={styles.cellSub}>{order.customerEmail}</span>
                    </td>
                    <td>
                      <Badge tone={order.status === "cancelled" ? "warn" : "good"}>
                        {order.status.replaceAll("_", " ")}
                      </Badge>
                    </td>
                    <td style={{ whiteSpace: "nowrap" }}>{dateLabel(order.createdAt)}</td>
                    <td className={styles.num}>{formatINR(order.totalPaise)}</td>
                    <td className={styles.num}>{formatINR(order.netSalesPaise)}</td>
                    <td>{order.commissionStatus ? <Badge>{order.commissionStatus}</Badge> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className={styles.note}>Showing up to 200 most recent orders. Use the filters to narrow the list.</p>
      </div>
    </PortalShell>
  );
}
