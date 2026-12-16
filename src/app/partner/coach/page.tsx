import { PortalShell } from "@/components/portal/PortalShell";
import { Badge, Card } from "@/components/portal/ui";
import { api } from "@/lib/api";
import { requireRole } from "@/lib/auth/dal";
import { PARTNER_ROLES } from "@/lib/auth/token";
import { partnerNav } from "../nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "../partner-pages.module.css";

export default async function CoachPage() {
  await loadSiteData();
  const user = await requireRole(PARTNER_ROLES, "/partner/coach");
  const { t } = await getT();
  const partner = (await api.get<{ partner: { id: string } | null }>("/partner/me")).partner;
  if (!partner) return null;
  const coach = await api.get<{
    followUps: { kind: string; message: string }[];
    upcoming: { name: string; date: string }[];
    messages: { en: string; hi: string };
  }>("/partner/coach");

  return (
    <PortalShell title="AI sales coach" user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.twoColEqual}>
        <Card title="Follow up today" subtitle="Priority outreach prompts for your pipeline.">
          <ul data-testid="follow-ups" className={styles.itemList}>
            {coach.followUps.map((f, i) => (
              <li key={i} className={styles.itemRow}>
                <div className={styles.itemMain}>
                  <span className={styles.itemTitle}>{f.message}</span>
                </div>
                <Badge tone="good">{f.kind}</Badge>
              </li>
            ))}
            {coach.followUps.length === 0 && <li className={styles.emptyState}>You&apos;re all caught up.</li>}
          </ul>
        </Card>

        <Card title="Upcoming gifting occasions" subtitle="Plan corporate and festive outreach ahead of peak demand.">
          <ul data-testid="occasions" className={styles.itemList}>
            {coach.upcoming.map((o) => (
              <li key={o.name} className={styles.itemRow}>
                <span className={styles.itemTitle}>{o.name}</span>
                <span className={styles.itemMeta}>{new Date(o.date).toLocaleDateString("en-IN")}</span>
              </li>
            ))}
          </ul>
        </Card>

        <Card title="Message you can send (English)" subtitle="Ready-to-share outreach template.">
          <p data-testid="msg-en" className={styles.callout}>
            {coach.messages.en}
          </p>
        </Card>

        <Card title="संदेश (हिन्दी)" subtitle="ग्राहकों को भेजने के लिए तैयार संदेश।">
          <p data-testid="msg-hi" lang="hi" className={styles.callout}>
            {coach.messages.hi}
          </p>
        </Card>
      </div>
    </PortalShell>
  );
}
