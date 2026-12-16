import type { Metadata } from "next";
import { api } from "@/lib/api";
import { PortalShell, Stat } from "@/components/portal/PortalShell";
import { Badge, Card } from "@/components/portal/ui";
import { requireRole } from "@/lib/auth/dal";
import { PARTNER_ROLES } from "@/lib/auth/token";
import { formatINR } from "@/lib/commerce/pricing";
import { partnerNav } from "./nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "./partner-pages.module.css";

export const metadata: Metadata = { title: "Partner portal", robots: { index: false } };

type Partner = {
  id: string;
  code: string;
  type: string;
  status: string;
  city: string | null;
  commissionBps: number;
  serviceFeeBps: number;
};

export default async function PartnerHome() {
  await loadSiteData();
  const user = await requireRole(PARTNER_ROLES, "/partner");
  const { t } = await getT();
  type Row = {
    id: string;
    orderId: string;
    orderNumber: string | null;
    eligibleBasePaise: number;
    rateBps: number;
    amountPaise: number;
    deductionsPaise: number;
    status: string;
  };
  const dash = await api.get<{
    partner: Partner | null;
    totals: Record<"pending" | "earned" | "approved" | "paid", number>;
    rows: Row[];
  }>("/partner/dashboard");
  const partner = dash.partner;
  if (!partner) {
    return (
      <PortalShell title="Partner portal" user={user} nav={[]}>
        <Card title="No partner profile linked">
          <p className={styles.emptyState}>No partner profile is linked to this account. Contact HSP.</p>
        </Card>
      </PortalShell>
    );
  }
  const { totals, rows } = dash;

  return (
    <PortalShell title={`${t("partner.portal")} · ${partner.code}`} user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        <div className={styles.summaryStrip}>
          <span>
            Category: <strong>{partner.type}</strong>
          </span>
          {partner.city && (
            <span>
              Location: <strong>{partner.city}</strong>
            </span>
          )}
          <Badge testId="partner-status" tone={partner.status === "active" ? "good" : "warn"}>
            {partner.status}
          </Badge>
          <span>
            Commission: <strong>{(partner.commissionBps / 100).toFixed(0)}%</strong>
            {partner.serviceFeeBps ? ` + ${(partner.serviceFeeBps / 100).toFixed(0)}% service fee` : ""}
          </span>
        </div>

        <section className={styles.statGrid4}>
          <Stat label={t("ledger.pending")} value={formatINR(totals.pending)} testId="ledger-pending" />
          <Stat label={t("ledger.earned")} value={formatINR(totals.earned)} testId="ledger-earned" />
          <Stat label={t("ledger.approved")} value={formatINR(totals.approved)} testId="ledger-approved" />
          <Stat label={t("ledger.paid")} value={formatINR(totals.paid)} testId="ledger-paid" />
        </section>

        <Card title={t("ledger.title")} subtitle="Commission accrued on realised attributed sales.">
          <div className={styles.tableWrap}>
            <table data-testid="ledger-table" className={styles.table}>
              <thead>
                <tr>
                  <th>Order</th>
                  <th className={styles.num}>Eligible base</th>
                  <th className={styles.num}>Rate</th>
                  <th className={styles.num}>Commission</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td><strong>{r.orderNumber ?? "—"}</strong></td>
                    <td className={styles.num}>{formatINR(r.eligibleBasePaise)}</td>
                    <td className={styles.num}>{(r.rateBps / 100).toFixed(1)}%</td>
                    <td className={styles.num}>{formatINR(r.amountPaise - r.deductionsPaise)}</td>
                    <td>
                      <Badge tone={r.status === "reversed" ? "warn" : "good"}>{r.status}</Badge>
                    </td>
                  </tr>
                ))}
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={5}>
                      <p className={styles.emptyState}>No commissions yet. Register a lead to get started.</p>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <p className={styles.note}>
            Commission is on net realised value excluding GST and freight. It becomes Earned after payment, delivery and
            reconciliation, Approved after the returns window, and Paid after payout (TDS deducted).
          </p>
        </Card>
      </div>
    </PortalShell>
  );
}
