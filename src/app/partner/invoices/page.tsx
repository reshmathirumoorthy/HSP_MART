import { api } from "@/lib/api";
import { PortalShell } from "@/components/portal/PortalShell";
import { Badge, Card, Flash, btnCls, inputCls } from "@/components/portal/ui";
import { requireRole } from "@/lib/auth/dal";
import { formatINR } from "@/lib/commerce/pricing";
import { partnerNav } from "../nav";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";
import { createResellerInvoiceAction } from "../actions";
import styles from "../partner-pages.module.css";

type Invoice = {
  id: string;
  number: string;
  issueDate: string;
  status: string;
  buyerName: string;
  buyerEmail?: string | null;
  buyerPhone?: string | null;
  totalPaise: number;
  subtotalPaise: number;
  taxPaise: number;
  currency: string;
  isDemo?: boolean;
  demoWatermark?: string | null;
  taxMode?: string | null;
};

export default async function PartnerInvoicesPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; ok?: string }>;
}) {
  await loadSiteData();
  const user = await requireRole(["reseller"] as any, "/partner/invoices");
  const { t } = await getT();
  const flash = await searchParams;
  let data: { invoices: Invoice[] } = { invoices: [] };
  let loadError = "";
  try {
    data = await api.get<{ invoices: Invoice[] }>("/partner/invoices");
  } catch (e: any) {
    loadError = e?.message || "Could not load invoices.";
  }

  return (
    <PortalShell title="Reseller invoices (Demo)" user={user} nav={partnerNav(t, user.role)}>
      <div className={styles.stack}>
        <div className={`${styles.callout} ${styles.calloutWarn}`}>
          <p className={styles.calloutTitle}>Demo Mode Notice</p>
          <span>
            <strong>DEMO MODE:</strong> Demo invoices use synthetic seller/tax fixtures only and must display{" "}
            <strong>DEMO - NOT A TAX INVOICE</strong>. Real GST invoice issuance is disabled until authoritative
            seller/product GST configuration is supplied.
          </span>
        </div>

        <Flash error={flash.error || loadError || undefined} ok={flash.ok} />

        <Card title="Create demo end-customer invoice">
          <form action={createResellerInvoiceAction} className="grid gap-4 md:grid-cols-2">
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Buyer name</span>
              <input name="buyerName" className={inputCls} required />
            </label>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Buyer email</span>
              <input name="buyerEmail" type="email" className={inputCls} />
            </label>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Buyer phone</span>
              <input name="buyerPhone" className={inputCls} />
            </label>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Buyer GSTIN (optional)</span>
              <input name="buyerGstin" className={`${inputCls} uppercase`} />
            </label>
            <label className={`${styles.field} md:col-span-2`}>
              <span className={styles.fieldLabel}>Buyer address</span>
              <input name="buyerAddress" className={inputCls} required />
            </label>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Buyer state code (2-digit)</span>
              <input name="buyerStateCode" className={inputCls} placeholder="27" required />
            </label>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Place of supply state code</span>
              <input name="placeOfSupplyStateCode" className={inputCls} placeholder="27" required />
            </label>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Place of supply name</span>
              <input name="placeOfSupplyName" className={inputCls} placeholder="Maharashtra" required />
            </label>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Issue date</span>
              <input name="issueDate" type="date" className={inputCls} required />
            </label>
            <label className={`${styles.field} md:col-span-2`}>
              <span className={styles.fieldLabel}>Notes</span>
              <input name="notes" className={inputCls} />
            </label>
            <label className="md:col-span-2 flex items-center gap-2 text-sm text-[#D4C6B4]">
              <input type="checkbox" name="reverseCharge" /> Reverse charge (demo)
            </label>
            <div className="md:col-span-2 border-t border-[var(--color-border)] pt-4 mt-1">
              <p className={styles.calloutTitle} style={{ marginBottom: "0.75rem" }}>Line item (demo)</p>
              <div className="grid gap-3 md:grid-cols-3">
                <label className={`${styles.field} md:col-span-2`}>
                  <span className={styles.fieldLabel}>Description</span>
                  <input name="item_1_description" className={inputCls} required />
                </label>
                <label className={styles.field}>
                  <span className={styles.fieldLabel}>HSN/SAC (synthetic demo only)</span>
                  <select name="item_1_hsnSac" className={inputCls} defaultValue="DEMO-HSN-0000">
                    <option value="DEMO-HSN-0000">DEMO-HSN-0000</option>
                    <option value="DEMO-SAC-0000">DEMO-SAC-0000</option>
                  </select>
                </label>
                <label className={styles.field}>
                  <span className={styles.fieldLabel}>UOM</span>
                  <input name="item_1_uom" className={inputCls} defaultValue="NOS" />
                </label>
                <label className={styles.field}>
                  <span className={styles.fieldLabel}>Quantity</span>
                  <input name="item_1_quantity" type="number" min="1" defaultValue="1" className={inputCls} required />
                </label>
                <label className={styles.field}>
                  <span className={styles.fieldLabel}>Unit price (paise)</span>
                  <input name="item_1_unitPricePaise" type="number" min="0" defaultValue="10000" className={inputCls} required />
                </label>
                <label className={styles.field}>
                  <span className={styles.fieldLabel}>Discount (paise)</span>
                  <input name="item_1_discountPaise" type="number" min="0" defaultValue="0" className={inputCls} />
                </label>
                <label className={styles.field}>
                  <span className={styles.fieldLabel}>Tax rate (bps, 1800=18%)</span>
                  <input name="item_1_taxRateBps" type="number" min="0" max="10000" defaultValue="1800" className={inputCls} />
                </label>
              </div>
            </div>
            <div className="md:col-span-2">
              <button className={btnCls}>Create demo invoice</button>
            </div>
          </form>
        </Card>

        <Card title="Issued demo invoices">
          {data.invoices.length === 0 ? (
            <p className={styles.emptyState}>No invoices yet.</p>
          ) : (
            <div className={styles.itemList}>
              {data.invoices.map((inv) => (
                <div key={inv.id} className={styles.itemRow} style={{ display: "grid", gap: "0.65rem" }}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className={styles.itemMain}>
                      <span className={styles.itemTitle}>
                        {inv.number} <Badge tone="good">{inv.status}</Badge> {inv.isDemo && <Badge tone="warn">DEMO</Badge>}
                      </span>
                      <span className={styles.itemMeta}>
                        {inv.issueDate} · {inv.buyerName} · {inv.taxMode || ""}
                      </span>
                    </div>
                    <div className="text-right">
                      <p className={styles.itemTitle}>{formatINR(inv.totalPaise)}</p>
                      <p className={styles.itemMeta}>
                        Subtotal {formatINR(inv.subtotalPaise)} · Tax {formatINR(inv.taxPaise)}
                      </p>
                    </div>
                  </div>
                  {inv.isDemo && (
                    <p className="text-xs font-semibold text-[#F5C794]">
                      {inv.demoWatermark || "DEMO - NOT A TAX INVOICE"}
                    </p>
                  )}
                  <details>
                    <summary className="cursor-pointer text-xs uppercase tracking-wider text-[#D8B879]">
                      View/print demo invoice
                    </summary>
                    <InvoiceDetail id={inv.id} />
                  </details>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </PortalShell>
  );
}

async function InvoiceDetail({ id }: { id: string }) {
  try {
    const data = await api.get<{ invoice: any; items: any[] }>(`/partner/invoices/${id}`);
    const inv = data.invoice;
    const items = data.items || [];
    return (
      <div className={styles.demoSheet}>
        <div className={styles.demoBanner}>
          <p className={styles.demoWatermark}>{inv.demoWatermark || "DEMO - NOT A TAX INVOICE"}</p>
          <p className={styles.itemMeta}>Synthetic demo data only. Not a valid GST tax invoice. No IRN/e-invoice.</p>
        </div>
        <div className="grid gap-3 text-xs md:grid-cols-2">
          <div>
            <p className={styles.calloutTitle}>Seller (DEMO)</p>
            <p>{inv.sellerName}</p>
            <p>{inv.sellerAddress}</p>
            <p>GSTIN: {inv.sellerGstin} (synthetic)</p>
            <p>State: {inv.sellerStateCode}</p>
          </div>
          <div>
            <p className={styles.calloutTitle}>Buyer</p>
            <p>{inv.buyerName}</p>
            <p>{inv.buyerAddress}</p>
            <p>GSTIN: {inv.buyerGstin || "—"}</p>
            <p>State: {inv.buyerStateCode}</p>
          </div>
          <div>
            <p><strong>Invoice No:</strong> {inv.number}</p>
            <p><strong>Date:</strong> {inv.issueDate}</p>
            <p><strong>Place of supply:</strong> {inv.placeOfSupplyName} ({inv.placeOfSupplyStateCode})</p>
          </div>
          <div>
            <p><strong>Tax mode:</strong> {inv.taxMode}</p>
            <p><strong>Reverse charge:</strong> {inv.reverseCharge ? "Yes" : "No"}</p>
            <p><strong>Status:</strong> {inv.status}</p>
          </div>
        </div>
        <div className={styles.tableWrap} style={{ marginTop: "0.85rem" }}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Description</th>
                <th>HSN/SAC</th>
                <th>UOM</th>
                <th>Qty</th>
                <th className={styles.num}>Rate</th>
                <th className={styles.num}>Disc</th>
                <th className={styles.num}>Taxable</th>
                <th className={styles.num}>Tax%</th>
                <th className={styles.num}>CGST</th>
                <th className={styles.num}>SGST</th>
                <th className={styles.num}>IGST</th>
                <th className={styles.num}>Total</th>
              </tr>
            </thead>
            <tbody>
              {items.map((it: any) => (
                <tr key={it.id}>
                  <td>{it.description}</td>
                  <td>{it.hsnSac}</td>
                  <td>{it.uom}</td>
                  <td>{it.quantity}</td>
                  <td className={styles.num}>{formatINR(it.unitPricePaise)}</td>
                  <td className={styles.num}>{formatINR(it.discountPaise || 0)}</td>
                  <td className={styles.num}>{formatINR(it.taxableValuePaise || it.lineSubtotalPaise)}</td>
                  <td className={styles.num}>{((it.taxRateBps || 0) / 100).toFixed(2)}%</td>
                  <td className={styles.num}>{formatINR(it.cgstPaise || 0)}</td>
                  <td className={styles.num}>{formatINR(it.sgstPaise || 0)}</td>
                  <td className={styles.num}>{formatINR(it.igstPaise || 0)}</td>
                  <td className={styles.num}><strong>{formatINR(it.lineTotalPaise)}</strong></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3 text-right text-xs text-[#D4C6B4]">
          <p>Taxable: {formatINR(inv.taxableValuePaise || inv.subtotalPaise)}</p>
          <p>CGST: {formatINR(inv.cgstPaise || 0)} | SGST: {formatINR(inv.sgstPaise || 0)} | IGST: {formatINR(inv.igstPaise || 0)}</p>
          <p className="mt-1 font-semibold text-[#F7F2E9]">Grand total: {formatINR(inv.totalPaise)}</p>
        </div>
      </div>
    );
  } catch (e: any) {
    return <p className="mt-2 text-xs text-[#F2A399]">Could not load invoice detail: {e?.message || "error"}</p>;
  }
}
