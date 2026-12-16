import type { Role } from "@/lib/auth/token";
import type { MessageKey } from "@/lib/i18n/dict";

type NavItem =
  | { href: string; key: MessageKey; roles?: readonly Role[] }
  | { href: string; label: string; roles?: readonly Role[] };
const FRANCHISE: readonly Role[] = ["franchise"];
const RESELLER: readonly Role[] = ["reseller"];

const ITEMS: readonly NavItem[] = [
  { href: "/franchise/dashboard", label: "Franchise", roles: FRANCHISE },
  { href: "/partner", key: "partner.nav.dashboard" },
  { href: "/partner/onboarding", key: "partner.nav.onboarding", roles: FRANCHISE },
  { href: "/partner/territories", key: "partner.nav.territories", roles: FRANCHISE },
  { href: "/partner/operations", key: "partner.nav.operations", roles: FRANCHISE },
  { href: "/partner/orders", key: "partner.nav.orders", roles: FRANCHISE },
  { href: "/partner/commissions", key: "partner.nav.commissions", roles: FRANCHISE },
  { href: "/partner/leads", key: "partner.nav.leads" },
  { href: "/partner/quotes", key: "partner.nav.quotes" },
  { href: "/partner/invoices", label: "Invoices", roles: RESELLER },
  { href: "/partner/coach", key: "partner.nav.coach" },
  { href: "/partner/complaints", key: "partner.nav.complaints" },
];

export const partnerNav = (t: (k: MessageKey) => string, role: Role) =>
  ITEMS.filter((item) => !item.roles || item.roles.includes(role))
    .map((item) => ({ href: item.href, label: "label" in item ? item.label : t(item.key) }));
