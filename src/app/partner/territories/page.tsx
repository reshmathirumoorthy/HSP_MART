import type { Metadata } from "next";
import { api } from "@/lib/api";
import { requireRole } from "@/lib/auth/dal";
import { type Role } from "@/lib/auth/token";
import { PortalShell } from "@/components/portal/PortalShell";
import { Badge, Card } from "@/components/portal/ui";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import { partnerNav } from "../nav";
import styles from "../partner-pages.module.css";

export const metadata: Metadata = { title: "My territories", robots: { index: false } };

type Territory = {
  id: string;
  name: string;
  state: string;
  district: string;
  city: string;
  status: string;
  createdAt: string | Date;
  updatedAt: string | Date;
};

const date = (value: string | Date) =>
  new Date(value).toLocaleDateString("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
  });

export default async function PartnerTerritories() {
  await loadSiteData();
  const user = await requireRole(["franchise"] as Role[], "/partner/territories");
  const { t } = await getT();
  const data = await api.get<{ partner: { code: string; status: string } | null; territories: Territory[] }>(
    "/partner/territories",
  );

  return (
    <PortalShell title={t("partner.nav.territories")} user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        {!data.partner && (
          <Card title="No franchise profile">
            <p data-testid="partner-territories-no-profile" className={styles.emptyState}>
              No franchise profile is linked to this account. Contact HSP.
            </p>
          </Card>
        )}
        {data.partner && (
          <>
            <div className={styles.summaryStrip}>
              <span>
                Franchise code: <strong>{data.partner.code}</strong>
              </span>
              <Badge testId="partner-territory-account-status" tone={data.partner.status === "active" ? "good" : "warn"}>
                {data.partner.status}
              </Badge>
              <span>Read-only assignment record</span>
            </div>

            <Card title={t("partner.nav.territories")} subtitle="Service areas assigned to your franchise by HSP operations.">
              {data.territories.length === 0 ? (
                <p data-testid="partner-territories-empty" className={styles.emptyState}>
                  No territories are assigned to your franchise yet.
                </p>
              ) : (
                <div className={styles.tableWrap}>
                  <table data-testid="partner-territories-table" className={styles.table}>
                    <thead>
                      <tr>
                        <th>Territory</th>
                        <th>City / service area</th>
                        <th>Status</th>
                        <th>Updated</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.territories.map((territory) => (
                        <tr key={territory.id} data-testid={`partner-territory-${territory.id}`}>
                          <td><strong>{territory.name}</strong></td>
                          <td>{[territory.city, territory.district, territory.state].filter(Boolean).join(", ")}</td>
                          <td>
                            <Badge tone={territory.status === "active" ? "good" : "neutral"}>{territory.status}</Badge>
                          </td>
                          <td style={{ whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>
                            {date(territory.updatedAt)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p className={styles.note}>
                Territory rights are non-exclusive. Contact HSP if any detail is incorrect; assignments cannot be
                changed here.
              </p>
            </Card>
          </>
        )}
      </div>
    </PortalShell>
  );
}
