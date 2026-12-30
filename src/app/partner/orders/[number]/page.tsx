import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getOrNull } from "@/lib/api";
import { requireRole } from "@/lib/auth/dal";
import { type Role } from "@/lib/auth/token";
import { PortalShell } from "@/components/portal/PortalShell";
import { Badge, Card, Row } from "@/components/portal/ui";
import { formatINR } from "@/lib/commerce/pricing";
import { dateLabel } from "@/lib/portalFilters";
import { partnerNav } from "../../nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "../../partner-pages.module.css";

export const metadata: Metadata = { title: "Attributed order", robots: { index: false } };

type Detail = {
  order: {
    number: string;
    status: string;
    source: string;
    channel: string | null;
    customer: string;
    customerEmail: string;
    createdAt: string | Date;
    deliveredAt: string | Date | null;
    subtotalPaise: number;
    gstPaise: number;
    freightPaise: number;
    totalPaise: number;
    netSalesPaise: number;
    collectedPaise: number;
    balancePaise: number;
    commissionStatus: string | null;
    commissionPaise: number;
  };
  lines: {
    productId: string;
    sku: string;
    name: string;
    quantity: number;
    creditedQuantity: number;
    unitPricePaise: number;
    gstRateBps: number;
    personalised: boolean;
  }[];
  payments: { amountPaise: number; refundedPaise: number; status: string; createdAt: string | Date }[];
  commission: {
    id: string;
    status: string;
    rateBps: number;
    eligibleBasePaise: number;
    amountPaise: number;
    deductionsPaise: number;
    netPaise: number;
    orderNumber: string;
    createdAt: string | Date;
    payoutStatus: string | null;
  }[];
};

export default async function FranchiseOrderDetailPage({ params }: { params: Promise<{ number: string }> }) {
  await loadSiteData();
  const { number } = await params;
  const user = await requireRole(["franchise"] as Role[], `/partner/orders/${number}`);
  const { t } = await getT();
  const data = await getOrNull<Detail>(`/partner/operations/orders/${encodeURIComponent(number)}`);
  if (!data) notFound();
  const o = data.order;

  return (
    <PortalShell title={`Order ${o.number}`} user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        <Link className={styles.backLink} href="/partner/orders">
          ← Back to attributed orders
        </Link>

        <div className={styles.twoColEqual}>
          <Card title="Order summary">
            <dl data-testid="franchise-order-summary">
              <Row label="Status" value={<Badge tone={o.status === "cancelled" ? "warn" : "good"}>{o.status.replaceAll("_", " ")}</Badge>} />
              <Row label="Customer" value={`${o.customer} · ${o.customerEmail}`} />
              <Row label="Channel" value={o.channel ?? o.source} />
              <Row label="Placed" value={dateLabel(o.createdAt)} />
              <Row label="Delivered" value={dateLabel(o.deliveredAt)} />
              <Row label="Order value" value={formatINR(o.totalPaise)} />
              <Row label="Credit-adjusted sales" value={formatINR(o.netSalesPaise)} />
              <Row label="Collected after refunds" value={formatINR(o.collectedPaise)} />
              <Row label="Balance" value={formatINR(o.balancePaise)} />
            </dl>
          </Card>

          <Card title="Commission">
            {data.commission.length === 0 ? (
              <p data-testid="franchise-order-commission-empty" className={styles.emptyState}>
                No commission has been accrued for this order.
              </p>
            ) : (
              <dl data-testid="franchise-order-commission">
                {data.commission.map((entry) => (
                  <div key={entry.id}>
                    <Row label="Status" value={<Badge tone={entry.status === "reversed" ? "warn" : "good"}>{entry.status}</Badge>} />
                    <Row label="Rate on record" value={`${(entry.rateBps / 100).toFixed(1)}%`} />
                    <Row label="Eligible base" value={formatINR(entry.eligibleBasePaise)} />
                    <Row label="Gross commission" value={formatINR(entry.amountPaise)} />
                    <Row label="Credit deduction" value={`− ${formatINR(entry.deductionsPaise)}`} />
                    <Row label="Net commission" value={formatINR(entry.netPaise)} />
                    <Row label="Payout" value={entry.payoutStatus ?? "Not requested"} />
                    <Row label="Last updated" value={dateLabel(entry.createdAt)} />
                  </div>
                ))}
              </dl>
            )}
            <p className={styles.note}>
              Commission rates and status changes are recorded by HSP systems; this page is read-only.
            </p>
          </Card>
        </div>

        <Card title="Order lines">
          {data.lines.length === 0 ? (
            <p className={styles.emptyState}>No line items recorded.</p>
          ) : (
            <div className={styles.tableWrap}>
              <table data-testid="franchise-order-lines" className={styles.table}>
                <thead>
                  <tr>
                    <th>Product</th>
                    <th>Quantity</th>
                    <th className={styles.num}>Unit price</th>
                    <th>GST</th>
                  </tr>
                </thead>
                <tbody>
                  {data.lines.map((line, index) => (
                    <tr key={`${line.productId}-${index}`}>
                      <td>
                        <strong>{line.name}</strong>
                        <span className={styles.cellSub}>{line.sku}</span>
                      </td>
                      <td>
                        {line.quantity}
                        {line.creditedQuantity > 0 && (
                          <span className={styles.cellSub}>{line.creditedQuantity} credited</span>
                        )}
                      </td>
                      <td className={styles.num}>{formatINR(line.unitPricePaise)}</td>
                      <td>{(line.gstRateBps / 100).toFixed(1)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card title="Payments recorded">
          {data.payments.length === 0 ? (
            <p className={styles.emptyState}>No payment records yet.</p>
          ) : (
            <ul data-testid="franchise-order-payments" className={styles.itemList}>
              {data.payments.map((payment, index) => (
                <li key={index} className={styles.itemRow}>
                  <span className={styles.itemMeta}>
                    {dateLabel(payment.createdAt)} · <Badge tone="good">{payment.status}</Badge>
                  </span>
                  <strong className={styles.itemTitle}>{formatINR(payment.amountPaise - payment.refundedPaise)}</strong>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </PortalShell>
  );
}
