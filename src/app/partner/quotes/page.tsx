import { api } from "@/lib/api";
import { PortalShell } from "@/components/portal/PortalShell";
import { Badge, btnCls, btnGhostCls, Card, Flash, inputCls } from "@/components/portal/ui";
import { requireRole } from "@/lib/auth/dal";
import { PARTNER_ROLES } from "@/lib/auth/token";
import { formatINR } from "@/lib/commerce/pricing";
import { partnerQuoteAction, partnerSendQuoteAction } from "../actions";
import { partnerNav } from "../nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "../partner-pages.module.css";

export default async function PartnerQuotesPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; ok?: string }>;
}) {
  await loadSiteData();
  const user = await requireRole(PARTNER_ROLES, "/partner/quotes");
  const { t } = await getT();
  const flash = await searchParams;
  const data = await api.get<{
    partner: { code: string; status: string } | null;
    leads: { id: string; name: string }[];
    quotes: {
      number: string;
      status: string;
      totalPaise: number;
      commissionPaise: number;
      createdAt: Date;
      customer: string;
    }[];
  }>("/partner/quotes");
  if (!data.partner) return null;
  const leads = data.leads;
  const quotes = data.quotes.map((q) => ({ q: { ...q, id: q.number }, customer: q.customer }));

  return (
    <PortalShell title="Quotes" user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        <Flash {...flash} />
        <div className={styles.twoCol}>
          <Card title="New quote for a lead" subtitle="Approved HSP catalogue pricing is applied automatically.">
            <form action={partnerQuoteAction} className={styles.formStack}>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Protected lead</span>
                <select name="customerId" aria-label="Lead" className={inputCls}>
                  {leads.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.fieldLabel}>Quote lines</span>
                <span className={styles.itemMeta}>
                  <code>SKU, quantity[, , branding notes]</code> — one item per line
                </span>
                <textarea name="lines" aria-label="Quote lines" rows={5} className={`${inputCls} font-mono`} />
              </label>
              <button className={btnCls} disabled={leads.length === 0}>
                Price quote
              </button>
            </form>
            {leads.length === 0 && (
              <p className={styles.note}>Register at least one lead first before creating a quote.</p>
            )}
          </Card>

          <Card title="Your quotes" subtitle="Track pricing approval and dispatch quotes directly to customers.">
            <ul data-testid="partner-quotes" className={styles.itemList}>
              {quotes.map(({ q, customer }) => (
                <li key={q.id} className={styles.itemRow}>
                  <div className={styles.itemMain}>
                    <span className={styles.itemTitle}>
                      {q.number} · {customer}
                    </span>
                    <span className={styles.itemMeta}>Total: {formatINR(q.totalPaise)}</span>
                  </div>
                  <div className={styles.itemBadges}>
                    <Badge tone={q.status === "pending_approval" ? "warn" : "good"}>
                      {q.status.replaceAll("_", " ")}
                    </Badge>
                    {q.status === "approved" && (
                      <form action={partnerSendQuoteAction.bind(null, q.number)}>
                        <button className={btnGhostCls}>Send</button>
                      </form>
                    )}
                  </div>
                </li>
              ))}
              {quotes.length === 0 && <li className={styles.emptyState}>No quotes created yet.</li>}
            </ul>
            <p className={styles.note}>
              Quotes below HSP&apos;s minimum margin wait for HSP approval before they can be sent.
            </p>
          </Card>
        </div>
      </div>
    </PortalShell>
  );
}
