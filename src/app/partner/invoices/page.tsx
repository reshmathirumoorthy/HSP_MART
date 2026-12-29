import { api } from "@/lib/api";
import { PortalShell } from "@/components/portal/PortalShell";
import { requireRole } from "@/lib/auth/dal";
import { partnerNav } from "../nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import { createResellerInvoiceAction } from "../actions";
import { ResellerInvoiceWorkspace, type InvoiceSummary } from "./ResellerInvoiceWorkspace";

export default async function PartnerInvoicesPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; ok?: string }>;
}) {
  await loadSiteData();
  const user = await requireRole(["reseller"], "/partner/invoices");
  const { t } = await getT();
  const flash = await searchParams;
  let data: { invoices: InvoiceSummary[] } = { invoices: [] };
  let loadError = "";
  try {
    data = await api.get<{ invoices: InvoiceSummary[] }>("/partner/invoices");
  } catch (e: unknown) {
    loadError = e instanceof Error ? e.message : "Could not load invoices.";
  }

  const defaultIssueDate = new Date().toISOString().slice(0, 10);

  return (
    <PortalShell title="Reseller invoices (Demo)" user={user} nav={partnerNav(t, user.role)}>
      <ResellerInvoiceWorkspace
        initialInvoices={data.invoices}
        initialError={flash.error || loadError || undefined}
        initialOk={flash.ok}
        defaultIssueDate={defaultIssueDate}
        createAction={createResellerInvoiceAction}
      />
    </PortalShell>
  );
}
