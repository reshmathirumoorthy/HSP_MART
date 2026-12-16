import type { Metadata } from "next";
import { api } from "@/lib/api";
import { PortalShell, Stat } from "@/components/portal/PortalShell";
import { Badge, btnCls, Card, Flash, inputCls } from "@/components/portal/ui";
import { requireRole } from "@/lib/auth/dal";
import { PARTNER_ROLES } from "@/lib/auth/token";
import { partnerGrievanceAction } from "../actions";
import { partnerNav } from "../nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "../partner-pages.module.css";

export const metadata: Metadata = { title: "Complaints", robots: { index: false } };

const CATEGORIES = ["damaged", "missing", "wrong_item", "quality", "delay", "billing", "other"];

export default async function PartnerComplaints({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; ok?: string }>;
}) {
  await loadSiteData();
  const user = await requireRole(PARTNER_ROLES, "/partner/complaints");
  const { t } = await getT();
  const flash = await searchParams;
  // The backend returns only complaints on orders attributed to this partner.
  const rows = await api.get<
    {
      number: string;
      orderNumber: string;
      category: string;
      description: string;
      status: string;
      resolution: string | null;
      dueAt: string;
      overdue: boolean;
    }[]
  >("/partner/grievances");

  const openCount = rows.filter((g) => !["resolved", "closed"].includes(g.status)).length;
  const overdueCount = rows.filter((g) => g.overdue).length;
  const resolvedCount = rows.length - openCount;

  return (
    <PortalShell title={t("partner.nav.complaints")} user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        <Flash {...flash} />

        <div className={styles.callout}>
          <p className={styles.calloutTitle}>Resolution Accountability</p>
          <span>
            <strong>HSP Mart owns the resolution.</strong> As a franchise or partner representative, you log and assist
            your customer while HSP coordinates corrective action and suppliers resolve supply defects.
          </span>
        </div>

        <div className={styles.statGrid3}>
          <Stat label="Open complaints" value={openCount} hint="Active cases under HSP review" />
          <Stat label="Overdue SLA" value={overdueCount} hint="Cases past target resolution date" />
          <Stat label="Resolved" value={resolvedCount} hint="Completed or closed cases" />
        </div>

        <div className={styles.twoCol}>
          <Card
            title="Log a complaint for your customer"
            subtitle="Submit verified issue details linked to an attributed order."
          >
            <form action={partnerGrievanceAction} className={styles.formStack}>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Order number</span>
                <input name="order" aria-label="Order number" placeholder="Order number (O-…)" className={inputCls} />
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Complaint category</span>
                <select name="category" aria-label="Problem type" className={inputCls} defaultValue="">
                  <option value="" disabled>What went wrong?</option>
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {c.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Problem description</span>
                <textarea
                  name="description"
                  aria-label="Describe the problem"
                  rows={4}
                  placeholder="Describe the issue, affected items, and customer impact (minimum 10 characters)…"
                  className={inputCls}
                />
              </label>
              <button className={btnCls}>Log complaint</button>
            </form>
            <p className={styles.note}>
              HSP owns the resolution. You assist your customer; suppliers fix supply defects.
            </p>
          </Card>

          <Card
            title="Your customers' complaints"
            subtitle="Live status and HSP resolution history on attributed orders."
          >
            <ul data-testid="partner-grievances" className={styles.itemList}>
              {rows.map((g) => (
                <li key={g.number} className={styles.itemRow}>
                  <div className={styles.itemMain}>
                    <span className={styles.itemTitle}>
                      {g.number} · Order {g.orderNumber}
                    </span>
                    <span className={styles.itemMeta}>
                      Category: {g.category.replaceAll("_", " ")} — {g.resolution ?? g.description}
                    </span>
                  </div>
                  <div className={styles.itemBadges}>
                    <Badge tone={["resolved", "closed"].includes(g.status) ? "good" : "warn"}>
                      {g.status.replaceAll("_", " ")}
                    </Badge>
                    {g.overdue && <Badge tone="warn">overdue</Badge>}
                  </div>
                </li>
              ))}
              {rows.length === 0 && (
                <li className={styles.emptyState}>
                  No complaints on your orders. All attributed deliveries are clear.
                </li>
              )}
            </ul>
          </Card>
        </div>
      </div>
    </PortalShell>
  );
}
