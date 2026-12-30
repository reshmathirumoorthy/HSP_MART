import type { Metadata } from "next";
import Link from "next/link";
import {
  ArrowUpRight,
  ClipboardCheck,
  IndianRupee,
  MapPin,
  MessageSquareWarning,
  Package,
  ShieldCheck,
  ShoppingBag,
  Users,
  Wallet,
} from "lucide-react";
import { api } from "@/lib/api";
import { formatINR } from "@/lib/commerce/pricing";
import type { MessageKey } from "@/lib/i18n/dict";
import { getT } from "@/lib/i18n/server";
import { dateLabel } from "@/lib/portalFilters";
import { loadSiteData } from "@/lib/siteData.server";
import styles from "./dashboard.module.css";

export const metadata: Metadata = { title: "Franchise dashboard", robots: { index: false } };

type Partner = {
  code: string;
  status: string;
  city: string | null;
  state: string | null;
  kycVerifiedAt: string | Date | null;
};

type Order = {
  id: string;
  number: string;
  status: string;
  customer: string;
  createdAt: string | Date;
  netSalesPaise: number;
  commissionStatus: string | null;
};

type Territory = {
  id: string;
  name: string;
  city: string;
  district: string;
  state: string;
  status: string;
};

type Payout = {
  id: string;
  netPaise: number;
  status: string;
  transferReference: string | null;
  createdAt: string | Date;
};

type Overview = {
  partner: Partner | null;
  metrics: {
    orders: number;
    activeOrders: number;
    netSalesPaise: number;
    outstandingPaise: number;
  };
  recentOrders: Order[];
  territories: Territory[];
  commissionTotals: Record<string, number>;
  payouts: Payout[];
};

type Step = { key: string; label: string; complete: boolean; requirements: string[] };

type OnboardingOverview = {
  partner: { id: string; code: string; status: string; kycVerifiedAt: string | Date | null } | null;
  profile: { businessName: string | null } | null;
  onboarding: {
    status: string;
    eligible: boolean;
    eligibilityReason: string | null;
    steps: Step[];
    readyForReview: boolean;
    completedAt: string | Date | null;
  };
};

type LeadsSummary = {
  leads: { id: string; status: string; protectionExpiresAt: string | Date }[];
};

type GrievanceItem = {
  number: string;
  status: string;
  overdue: boolean;
};

const PARTNER_STATUS_KEYS: Record<string, MessageKey> = {
  applied: "status.applied",
  kyc_pending: "status.kycPending",
  active: "status.active",
  suspended: "status.suspended",
  rejected: "status.rejected",
  terminated: "status.terminated",
};

const ONBOARDING_STATUS_KEYS: Record<string, MessageKey> = {
  not_started: "status.notStarted",
  in_progress: "status.inProgress",
  completed: "status.completed",
};

const TERRITORY_STATUS_KEYS: Record<string, MessageKey> = {
  active: "status.active",
  inactive: "status.inactive",
};

const COMMISSION_STATUS_KEYS: Record<string, MessageKey> = {
  pending: "ledger.pending",
  earned: "ledger.earned",
  approved: "ledger.approved",
  paid: "ledger.paid",
  reversed: "ledger.reversed",
};

const PAYOUT_STATUS_KEYS: Record<string, MessageKey> = {
  requested: "payout.requested",
  approved: "ledger.approved",
  processing: "payout.processing",
  processed: "payout.processed",
  failed: "payout.failed",
};

const ORDER_STATUS_KEYS: Record<string, MessageKey> = {
  confirmed: "order.confirmed",
  awaiting_artwork: "order.awaitingArtwork",
  production_approved: "order.productionApproved",
  po_issued: "order.poIssued",
  dispatched: "order.dispatched",
  delivered: "order.delivered",
  closed: "order.closed",
  cancelled: "order.cancelled",
};

const COMMISSION_STATUSES = ["pending", "earned", "approved", "paid", "reversed"] as const;
const GOOD_STATUSES = new Set([
  "active",
  "completed",
  "approved",
  "paid",
  "earned",
  "delivered",
  "closed",
  "processed",
]);
const WARN_STATUSES = new Set([
  "applied",
  "kyc_pending",
  "not_started",
  "in_progress",
  "suspended",
  "rejected",
  "terminated",
  "inactive",
  "cancelled",
  "reversed",
  "requested",
  "processing",
  "failed",
]);
const RESTRICTED_STATUSES = new Set(["suspended", "rejected", "terminated"]);

const label = (
  t: (key: MessageKey) => string,
  map: Record<string, MessageKey>,
  value: string | null | undefined,
) => {
  if (!value) return "—";
  const key = map[value];
  return key ? t(key) : value.replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
};

const money = (value: number | undefined | null) =>
  typeof value === "number" && Number.isFinite(value) ? formatINR(value) : "—";

const chipClass = (status: string | null | undefined) => {
  const tone = !status
    ? ""
    : GOOD_STATUSES.has(status)
      ? styles.chipGood
      : WARN_STATUSES.has(status)
        ? styles.chipWarn
        : "";
  return `${styles.chip} ${tone}`.trim();
};

export default async function FranchiseDashboardPage() {
  await loadSiteData();
  const [operations, onboarding, leadsData, grievancesData, { locale, t }] = await Promise.all([
    api.get<Overview>("/partner/operations/overview"),
    api.get<OnboardingOverview>("/partner/onboarding"),
    api.get<LeadsSummary>("/partner/leads").catch(() => null),
    api.get<GrievanceItem[]>("/partner/grievances").catch(() => null),
    getT(),
  ]);

  const partner = operations.partner;
  const onboardingPartner = onboarding.partner;
  const status = partner?.status ?? onboardingPartner?.status ?? null;
  const code = partner?.code ?? onboardingPartner?.code ?? null;
  const kycVerifiedAt = partner?.kycVerifiedAt ?? onboardingPartner?.kycVerifiedAt ?? null;
  const businessName = onboarding.profile?.businessName?.trim() || null;
  const activeTerritories = operations.territories.filter((territory) => territory.status === "active").length;
  const restricted = status !== null && RESTRICTED_STATUSES.has(status);
  const steps = onboarding.onboarding.steps;
  const onboardingCtaKey: MessageKey =
    onboarding.onboarding.status === "completed" || onboarding.onboarding.readyForReview
      ? "franchise.dashboard.viewOnboarding"
      : "franchise.dashboard.continueOnboarding";

  const now = new Date();
  const allLeads = leadsData?.leads ?? [];
  const activeProtectedLeads = allLeads.filter((l) => new Date(l.protectionExpiresAt) >= now).length;
  const allGrievances = grievancesData ?? [];
  const openGrievances = allGrievances.filter((g) => !["resolved", "closed"].includes(g.status)).length;
  const overdueGrievances = allGrievances.filter((g) => g.overdue).length;

  return (
    <div className={styles.page} lang={locale} data-testid="franchise-dashboard" aria-label={t("franchise.dashboard.title")}>
      {/* Welcome & Partner Header */}
      <section className={styles.intro}>
        <div className={styles.introTop}>
          <div className={styles.introCopy}>
            <p className={styles.eyebrow}>
              <span className={styles.eyebrowRule} aria-hidden="true" />
              {t("franchise.dashboard.eyebrow")}
            </p>
            <h1 className={styles.title}>{t("franchise.dashboard.welcome")}</h1>
            <p className={styles.businessLine}>{businessName ?? t("franchise.dashboard.yourBusiness")}</p>
            <p className={styles.subtitle}>{t("franchise.dashboard.subtitle")}</p>
          </div>
          <div className={styles.introStatus}>
            <span className={chipClass(status)} data-testid="franchise-dashboard-status">
              {status ? label(t, PARTNER_STATUS_KEYS, status) : t("franchise.dashboard.unavailable")}
            </span>
            {code && (
              <span className={styles.code}>
                {t("franchise.dashboard.code")}: <strong>{code}</strong>
              </span>
            )}
          </div>
        </div>

        {/* Quick Actions Bar */}
        <div className={styles.quickActions} aria-label="Quick actions">
          <Link href="/partner/leads" className={styles.quickBtnPrimary}>
            <Users size={15} aria-hidden="true" />
            Register Lead
          </Link>
          <Link href="/partner/orders" className={styles.quickBtn}>
            <Package size={15} aria-hidden="true" />
            Attributed Orders
          </Link>
          <Link href="/partner/commissions" className={styles.quickBtn}>
            <Wallet size={15} aria-hidden="true" />
            Commission Ledger
          </Link>
          <Link href="/partner/complaints" className={styles.quickBtn}>
            <MessageSquareWarning size={15} aria-hidden="true" />
            Customer Complaints
          </Link>
          <Link href="/franchise/onboarding" className={styles.quickBtn}>
            <ClipboardCheck size={15} aria-hidden="true" />
            {t(onboardingCtaKey)}
          </Link>
        </div>
      </section>

      {!partner && !onboardingPartner ? (
        <section className={styles.card} data-testid="franchise-dashboard-empty">
          <div className={styles.cardHeader}>
            <h2 className={styles.cardTitle}>{t("franchise.dashboard.noProfile")}</h2>
          </div>
          <p className={styles.empty}>
            {onboarding.onboarding.eligibilityReason || t("franchise.dashboard.noProfileHelp")}
          </p>
        </section>
      ) : (
        <>
          {/* Overview KPI Statistics */}
          <section className={styles.stats} aria-label={t("franchise.dashboard.eyebrow")}>
            <div className={styles.stat}>
              <div className={styles.statTop}>
                <span className={styles.statLabel}>{t("franchise.dashboard.orders")}</span>
                <span className={styles.statIcon} aria-hidden="true"><ShoppingBag size={16} /></span>
              </div>
              <strong className={styles.statValue} data-testid="franchise-stat-orders">
                {partner ? operations.metrics.orders : "—"}
              </strong>
              <span className={styles.statSub}>
                {partner ? `${operations.metrics.activeOrders} ${t("franchise.dashboard.activeOrders").toLowerCase()}` : "—"}
              </span>
            </div>

            <div className={styles.stat}>
              <div className={styles.statTop}>
                <span className={styles.statLabel}>{t("franchise.dashboard.netSales")}</span>
                <span className={styles.statIcon} aria-hidden="true"><IndianRupee size={16} /></span>
              </div>
              <strong className={styles.statValue}>{partner ? money(operations.metrics.netSalesPaise) : "—"}</strong>
              <span className={styles.statSub}>
                {t("franchise.dashboard.outstanding")}: {partner ? money(operations.metrics.outstandingPaise) : "—"}
              </span>
            </div>

            <Link href="/partner/leads" className={styles.statLink}>
              <div className={styles.statTop}>
                <span className={styles.statLabel}>Protected Leads</span>
                <span className={styles.statIcon} aria-hidden="true"><Users size={16} /></span>
              </div>
              <strong className={styles.statValue}>{activeProtectedLeads}</strong>
              <span className={styles.statSub}>
                {allLeads.length} total registered <ArrowUpRight size={13} aria-hidden="true" />
              </span>
            </Link>

            <Link href="/partner/complaints" className={styles.statLink}>
              <div className={styles.statTop}>
                <span className={styles.statLabel}>Open Complaints</span>
                <span className={styles.statIcon} aria-hidden="true"><MessageSquareWarning size={16} /></span>
              </div>
              <strong className={styles.statValue}>{openGrievances}</strong>
              <span className={styles.statSub}>
                {overdueGrievances > 0 ? `${overdueGrievances} overdue · ` : ""}{allGrievances.length} total{" "}
                <ArrowUpRight size={13} aria-hidden="true" />
              </span>
            </Link>
          </section>

          <div className={styles.sectionGrid}>
            <section className={styles.card} data-testid="franchise-dashboard-commissions">
              <div className={styles.cardHeader}>
                <div className={styles.cardTitleGroup}>
                  <span className={styles.cardIcon} aria-hidden="true"><Wallet size={17} /></span>
                  <h2 className={styles.cardTitle}>{t("franchise.dashboard.commissionPosition")}</h2>
                </div>
                <Link href="/partner/commissions" className={styles.cardActionLink}>
                  Ledger <ArrowUpRight size={14} aria-hidden="true" />
                </Link>
              </div>
              <div className={styles.cardBody}>
                {COMMISSION_STATUSES.map((commissionStatus) => (
                  <div className={styles.row} key={commissionStatus}>
                    <span className={styles.rowLabel}>{label(t, COMMISSION_STATUS_KEYS, commissionStatus)}</span>
                    <strong className={styles.rowValue}>{money(operations.commissionTotals[commissionStatus])}</strong>
                  </div>
                ))}
              </div>
            </section>

            <section className={styles.card} data-testid="franchise-dashboard-onboarding">
              <div className={styles.cardHeader}>
                <div className={styles.cardTitleGroup}>
                  <span className={styles.cardIcon} aria-hidden="true"><ClipboardCheck size={17} /></span>
                  <h2 className={styles.cardTitle}>{t("franchise.dashboard.onboarding")}</h2>
                </div>
                <span className={chipClass(onboarding.onboarding.status)}>
                  {label(t, ONBOARDING_STATUS_KEYS, onboarding.onboarding.status)}
                </span>
              </div>
              <div className={styles.cardBody}>
                <Link
                  className={styles.cta}
                  href="/franchise/onboarding"
                  data-testid="franchise-onboarding-cta"
                >
                  {t(onboardingCtaKey)}
                  <ArrowUpRight size={15} aria-hidden="true" />
                </Link>
                {onboarding.onboarding.readyForReview && (
                  <p className={`${styles.notice} ${styles.noticeGood}`}>{t("franchise.dashboard.readyReview")}</p>
                )}
                {!onboarding.onboarding.eligible && onboarding.onboarding.eligibilityReason && (
                  <p className={`${styles.notice} ${styles.noticeWarn}`}>
                    {onboarding.onboarding.eligibilityReason}
                  </p>
                )}
                {onboarding.onboarding.completedAt && (
                  <p className={styles.cardMeta}>
                    {t("franchise.dashboard.complete")} · {dateLabel(onboarding.onboarding.completedAt)}
                  </p>
                )}
                <ol className={styles.steps}>
                  {steps.length === 0 ? (
                    <li className={styles.empty}>{t("franchise.dashboard.unavailable")}</li>
                  ) : (
                    steps.map((step) => (
                      <li
                        key={step.key}
                        className={`${styles.step} ${step.complete ? styles.stepComplete : ""}`}
                        data-testid={`franchise-onboarding-step-${step.key}`}
                      >
                        <p className={styles.stepLabel}>{step.label}</p>
                        <p className={styles.stepMeta}>
                          {step.complete
                            ? t("franchise.dashboard.complete")
                            : step.requirements[0] ?? t("franchise.dashboard.pending")}
                        </p>
                      </li>
                    ))
                  )}
                </ol>
              </div>
            </section>

            <section className={styles.card} data-testid="franchise-dashboard-territories">
              <div className={styles.cardHeader}>
                <div className={styles.cardTitleGroup}>
                  <span className={styles.cardIcon} aria-hidden="true"><MapPin size={17} /></span>
                  <h2 className={styles.cardTitle}>{t("franchise.dashboard.territories")}</h2>
                </div>
                {partner && (
                  <span className={styles.cardHint}>
                    {activeTerritories} {label(t, TERRITORY_STATUS_KEYS, "active")}
                  </span>
                )}
              </div>
              <div className={styles.cardBody}>
                {operations.territories.length === 0 ? (
                  <p className={styles.empty}>{t("franchise.dashboard.noTerritories")}</p>
                ) : (
                  <ul className={styles.list}>
                    {operations.territories.map((territory) => (
                      <li className={styles.listItem} key={territory.id}>
                        <span>
                          <span className={styles.listTitle}>{territory.name}</span>
                          <span className={styles.listMeta}>
                            {[territory.city, territory.district, territory.state].filter(Boolean).join(", ")}
                          </span>
                        </span>
                        <span className={chipClass(territory.status)}>
                          {label(t, TERRITORY_STATUS_KEYS, territory.status)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>

            <section className={styles.card} data-testid="franchise-dashboard-account">
              <div className={styles.cardHeader}>
                <div className={styles.cardTitleGroup}>
                  <span className={styles.cardIcon} aria-hidden="true"><ShieldCheck size={17} /></span>
                  <h2 className={styles.cardTitle}>{t("franchise.dashboard.accountStatus")}</h2>
                </div>
              </div>
              <div className={styles.cardBody}>
                <div className={styles.row}>
                  <span className={styles.rowLabel}>{t("franchise.dashboard.partnerStatus")}</span>
                  <strong className={styles.rowValue}>{label(t, PARTNER_STATUS_KEYS, status)}</strong>
                </div>
                <div className={styles.row}>
                  <span className={styles.rowLabel}>{t("franchise.dashboard.kyc")}</span>
                  <strong className={styles.rowValue}>
                    {kycVerifiedAt
                      ? `${t("franchise.status.verified")} · ${dateLabel(kycVerifiedAt)}`
                      : t("franchise.status.pending")}
                  </strong>
                </div>
                <div className={styles.row}>
                  <span className={styles.rowLabel}>{t("franchise.dashboard.onboardingStatus")}</span>
                  <strong className={styles.rowValue}>{label(t, ONBOARDING_STATUS_KEYS, onboarding.onboarding.status)}</strong>
                </div>
                {partner && (
                  <div className={styles.row}>
                    <span className={styles.rowLabel}>{t("franchise.dashboard.area")}</span>
                    <strong className={styles.rowValue}>
                      {[partner.city, partner.state].filter(Boolean).join(", ") || t("franchise.dashboard.unavailable")}
                    </strong>
                  </div>
                )}
                {restricted && <p className={`${styles.notice} ${styles.noticeWarn}`}>{t("franchise.dashboard.readOnlyNotice")}</p>}
              </div>
            </section>

            <section className={`${styles.card} ${styles.wide}`} data-testid="franchise-dashboard-orders">
              <div className={styles.cardHeader}>
                <div className={styles.cardTitleGroup}>
                  <span className={styles.cardIcon} aria-hidden="true"><Package size={17} /></span>
                  <h2 className={styles.cardTitle}>{t("franchise.dashboard.recentOrders")}</h2>
                </div>
                <Link href="/partner/orders" className={styles.cardActionLink}>
                  All orders <ArrowUpRight size={14} aria-hidden="true" />
                </Link>
              </div>
              <div className={styles.cardBody}>
                {operations.recentOrders.length === 0 ? (
                  <p className={styles.empty}>{t("franchise.dashboard.noOrders")}</p>
                ) : (
                  <div className={styles.tableWrap}>
                    <table className={styles.table}>
                      <thead>
                        <tr>
                          <th className={styles.th}>{t("franchise.dashboard.order")}</th>
                          <th className={styles.th}>{t("franchise.dashboard.customer")}</th>
                          <th className={styles.th}>{t("franchise.dashboard.date")}</th>
                          <th className={styles.th}>{t("franchise.dashboard.orderStatus")}</th>
                          <th className={`${styles.th} ${styles.numeric}`}>{t("franchise.dashboard.netSalesShort")}</th>
                          <th className={styles.th}>{t("franchise.dashboard.commission")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {operations.recentOrders.map((order) => (
                          <tr key={order.id} className={styles.tr}>
                            <td className={styles.td}>
                              <Link href={`/partner/orders/${encodeURIComponent(order.number)}`} className={styles.orderLink}>
                                <strong>{order.number}</strong>
                              </Link>
                            </td>
                            <td className={styles.td}>{order.customer}</td>
                            <td className={styles.td}>{dateLabel(order.createdAt)}</td>
                            <td className={styles.td}>
                              <span className={chipClass(order.status)}>
                                {label(t, ORDER_STATUS_KEYS, order.status)}
                              </span>
                            </td>
                            <td className={`${styles.td} ${styles.numeric}`}>{money(order.netSalesPaise)}</td>
                            <td className={styles.td}>
                              {order.commissionStatus ? (
                                <span className={chipClass(order.commissionStatus)}>
                                  {label(t, COMMISSION_STATUS_KEYS, order.commissionStatus)}
                                </span>
                              ) : (
                                "—"
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </section>

            <section className={`${styles.card} ${styles.wide}`} data-testid="franchise-dashboard-payouts">
              <div className={styles.cardHeader}>
                <div className={styles.cardTitleGroup}>
                  <span className={styles.cardIcon} aria-hidden="true"><IndianRupee size={17} /></span>
                  <h2 className={styles.cardTitle}>{t("franchise.dashboard.recentPayouts")}</h2>
                </div>
              </div>
              <div className={styles.cardBody}>
                {operations.payouts.length === 0 ? (
                  <p className={styles.empty}>{t("franchise.dashboard.noPayouts")}</p>
                ) : (
                  <ul className={styles.list}>
                    {operations.payouts.map((payout) => (
                      <li className={styles.listItem} key={payout.id}>
                        <span>
                          <span className={styles.listTitle}>{dateLabel(payout.createdAt)}</span>
                          <span className={styles.listMeta}>
                            {payout.transferReference ?? t("franchise.dashboard.referencePending")}
                          </span>
                        </span>
                        <span className={styles.listValue}>
                          {money(payout.netPaise)}{" "}
                          <span className={chipClass(payout.status)}>{label(t, PAYOUT_STATUS_KEYS, payout.status)}</span>
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
                <p className={styles.cardHint}>{t("franchise.dashboard.payoutNote")}</p>
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
