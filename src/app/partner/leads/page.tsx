import { api } from "@/lib/api";
import { PortalShell, Stat } from "@/components/portal/PortalShell";
import { Badge, btnCls, btnGhostCls, Card, Flash, inputCls } from "@/components/portal/ui";
import { requireRole } from "@/lib/auth/dal";
import { PARTNER_ROLES } from "@/lib/auth/token";
import { registerLeadAction } from "../actions";
import { partnerNav } from "../nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "../partner-pages.module.css";

export default async function LeadsPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; ok?: string; q?: string; filter?: string }>;
}) {
  await loadSiteData();
  const user = await requireRole(PARTNER_ROLES, "/partner/leads");
  const { t } = await getT();
  const params = await searchParams;
  const query = (params.q ?? "").trim().toLowerCase();
  const filter = (params.filter ?? "all").toLowerCase();

  // Isolation: the backend returns only this partner's own leads.
  const data = await api.get<{
    partner: { code: string; status: string } | null;
    leads: { id: string; status: string; protectionExpiresAt: Date; name: string; email: string }[];
  }>("/partner/leads");

  const now = new Date();
  const allLeads = data.leads.map((l) => {
    const expires = new Date(l.protectionExpiresAt);
    const expired = expires < now;
    const days = Math.max(0, Math.ceil((expires.getTime() - now.getTime()) / 86_400_000));
    return { l, c: { name: l.name, email: l.email }, expired, days };
  });

  const activeCount = allLeads.filter((x) => !x.expired).length;
  const expiredCount = allLeads.length - activeCount;

  const filteredLeads = allLeads.filter(({ c, expired }) => {
    if (filter === "active" && expired) return false;
    if (filter === "expired" && !expired) return false;
    if (query && !c.name.toLowerCase().includes(query) && !c.email.toLowerCase().includes(query)) return false;
    return true;
  });

  return (
    <PortalShell title="Leads" user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        <Flash error={params.error} ok={params.ok} />

        <div className={styles.statGrid3}>
          <Stat label="Total leads" value={allLeads.length} hint="Registered under your partner account" />
          <Stat label="Protected customers" value={activeCount} hint="Active 90-day attribution window" />
          <Stat label="Expired protection" value={expiredCount} hint="Past the protection period" />
        </div>

        <div className={styles.twoCol}>
          <Card
            title="Register a lead"
            subtitle="Lock attribution for a new organisation or individual buyer for 90 days."
          >
            <form action={registerLeadAction} className={styles.formStack}>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Customer name</span>
                <input name="name" aria-label="Customer name" placeholder="Company or person" className={inputCls} />
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Customer email</span>
                <input name="email" aria-label="Customer email" placeholder="buyer@company.com" className={inputCls} />
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Customer type</span>
                <select name="kind" aria-label="Customer type" className={inputCls}>
                  <option value="organisation">Organisation</option>
                  <option value="individual">Individual</option>
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Lead source</span>
                <input name="source" aria-label="Source" placeholder="Referral, event, WhatsApp…" className={inputCls} />
              </label>
              <button className={btnCls}>Register lead</button>
            </form>
            <p className={styles.note}>
              Self-referrals and duplicate registrations of already-protected customers are automatically declined.
            </p>
          </Card>

          <Card
            title="Your protected customers"
            subtitle="Track attribution status and remaining protection days."
          >
            <form method="get" className={styles.filterBar} role="search" aria-label="Filter leads">
              <div className={styles.filterSearch}>
                <input
                  name="q"
                  aria-label="Search leads"
                  placeholder="Search by customer name or email…"
                  defaultValue={params.q ?? ""}
                  className={inputCls}
                />
              </div>
              <div className={styles.filterSelect}>
                <select name="filter" aria-label="Filter by protection status" defaultValue={filter} className={inputCls}>
                  <option value="all">All leads</option>
                  <option value="active">Active protection</option>
                  <option value="expired">Expired</option>
                </select>
              </div>
              <button type="submit" className={btnGhostCls}>Filter</button>
            </form>

            <ul data-testid="lead-list" className={styles.itemList}>
              {filteredLeads.map(({ l, c, expired, days }) => (
                <li key={l.id} className={styles.itemRow}>
                  <div className={styles.itemMain}>
                    <span className={styles.itemTitle}>{c.name}</span>
                    <span className={styles.itemMeta}>{c.email}</span>
                  </div>
                  <div className={styles.itemBadges}>
                    <Badge tone={expired ? "warn" : "good"}>
                      {expired ? "expired" : `${l.status} · ${days}d left`}
                    </Badge>
                  </div>
                </li>
              ))}
              {filteredLeads.length === 0 && (
                <li className={styles.emptyState}>
                  {allLeads.length === 0
                    ? "No leads registered yet. Register a new buyer on the left to begin 90-day attribution protection."
                    : "No leads match your current search or filter."}
                </li>
              )}
            </ul>
          </Card>
        </div>
      </div>
    </PortalShell>
  );
}
