"""Reseller-issued end-customer invoices (DEMO-SAFE workflow).

HSP Mart sells to the reseller (existing order flow). The reseller sells to and
invoices the end customer. These records are distinct from HSP Mart order invoices.

DEMO SAFETY:
- Real GST invoice issuance is DISABLED until authoritative seller/product GST
  configuration is supplied.
- Demo mode uses synthetic seller fixtures only and marks every invoice with:
  "DEMO - NOT A TAX INVOICE".
- No real/guessed HSP GSTIN, legal name, address, HSN/SAC, or tax config is used.
- No IRN/e-invoice/QR/e-way bill support.
"""
import os
import re
from datetime import date as date_type
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import Connection

from ..config import settings
from ..db import all_, one, run
from ..errors import fail
from .common import doc_number, is_email, is_uuid
from .partners import partner_for_user

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
STATE_CODE_RE = re.compile(r"^(0[1-9]|[1-2][0-9]|3[0-8])$")  # 01-38 (valid GST state/UT codes)
DEMO_WATERMARK = "DEMO - NOT A TAX INVOICE"

# Synthetic DEMO fixture only. Never use for real tax invoices.
DEMO_SELLER = {
    "name": "DEMO SELLER - NOT A REAL HSP ENTITY",
    "address": "DEMO ADDRESS, DEMO CITY, DEMO STATE - NOT FOR TAX USE",
    "gstin": "DEMO-GSTIN-NOT-REAL",
    "state_code": "27",  # synthetic demo state code used only in demo mode
}

DEMO_ALLOWED_HSN_SAC = {"DEMO-HSN-0000", "DEMO-SAC-0000"}


def _norm_gstin(v) -> str:
    return re.sub(r"\s+", "", str(v or "")).upper()


def _norm_state_code(v) -> str:
    s = str(v or "").strip()
    if re.fullmatch(r"\d", s):
        s = "0" + s
    return s


def _demo_mode_enabled() -> bool:
    if settings().production:
        return False
    return str(os.getenv("RESELLER_INVOICE_DEMO_MODE", "")).strip() == "1"


def _eligible_reseller(conn: Connection, user):
    p = partner_for_user(conn, user.id)
    if not p or p["type"] != "reseller" or p["status"] != "active":
        fail("Only an active reseller partner can issue reseller invoices.")
    gstin = _norm_gstin(p.get("gstin"))
    if not gstin or str(p.get("gstin_verification_status") or "") != "verified":
        fail("Reseller GSTIN must be verified before issuing end-customer invoices.")
    return p


def _money_int(v, name: str, *, min_value: int = 0) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        fail(f"{name} must be an integer in paise.")
    if v < min_value:
        fail(f"{name} is invalid.")
    return v


def _qty_int(v) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < 1 or v > 100000:
        fail("Quantity must be a whole number between 1 and 100000.")
    return v


def _tax_bps(v) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > 10000:
        fail("Tax rate must be an integer in basis points (0-10000).")
    return v


def _calc_tax_paise(taxable_paise: int, tax_rate_bps: int) -> int:
    # Integer paise calculation with deterministic half-up rounding.
    return int((Decimal(taxable_paise) * Decimal(tax_rate_bps) / Decimal(10000)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _normalize_item(raw: dict) -> dict:
    if not isinstance(raw, dict):
        fail("Each invoice item must be an object.")
    description = " ".join(str(raw.get("description") or "").split())
    if not description:
        fail("Each invoice item needs a description.")
    hsn_sac = " ".join(str(raw.get("hsnSac") or raw.get("hsn_sac") or "").split()).upper()
    if hsn_sac not in DEMO_ALLOWED_HSN_SAC:
        fail("HSN/SAC is required. For demo mode use synthetic fixture values DEMO-HSN-0000 or DEMO-SAC-0000 only.")
    uom = " ".join(str(raw.get("uom") or "").split()).upper() or "NOS"
    if len(uom) > 10:
        fail("UOM is too long.")
    quantity = _qty_int(raw.get("quantity"))
    unit_price_paise = _money_int(raw.get("unitPricePaise"), "Unit price")
    discount_paise = _money_int(raw.get("discountPaise", 0), "Discount")
    gross = quantity * unit_price_paise
    if discount_paise > gross:
        fail("Discount cannot exceed line gross amount.")
    taxable = gross - discount_paise
    tax_rate_bps = _tax_bps(raw.get("taxRateBps", 0))
    return {
        "description": description[:300],
        "hsn_sac": hsn_sac,
        "uom": uom,
        "quantity": quantity,
        "unit_price_paise": unit_price_paise,
        "discount_paise": discount_paise,
        "taxable_value_paise": taxable,
        "tax_rate_bps": tax_rate_bps,
    }


def _issue_date(value) -> str:
    if not value:
        return date_type.today().isoformat()
    s = str(value).strip()
    try:
        return date_type.fromisoformat(s).isoformat()
    except Exception:
        fail("Issue date must be YYYY-MM-DD.")
        raise


def create_reseller_invoice(conn: Connection, user, payload: dict) -> dict:
    p = _eligible_reseller(conn, user)
    if not _demo_mode_enabled():
        fail("Real GST invoice issuance is disabled until authoritative seller/product tax configuration is supplied. Enable DEMO mode with synthetic fixtures only for demo/testing.")
    data = payload or {}
    buyer_name = " ".join(str(data.get("buyerName") or "").split())
    buyer_email = str(data.get("buyerEmail") or "").strip().lower()
    buyer_phone = re.sub(r"\D", "", str(data.get("buyerPhone") or ""))
    buyer_address = " ".join(str(data.get("buyerAddress") or "").split())
    buyer_gstin = _norm_gstin(data.get("buyerGstin"))
    buyer_state_code = _norm_state_code(data.get("buyerStateCode"))
    place_of_supply_state_code = _norm_state_code(data.get("placeOfSupplyStateCode") or buyer_state_code)
    place_of_supply_name = " ".join(str(data.get("placeOfSupplyName") or "").split())[:100]
    notes = " ".join(str(data.get("notes") or "").split())[:500]
    reverse_charge = bool(data.get("reverseCharge", False))

    if not buyer_name:
        fail("Buyer name is required.")
    if buyer_email and not is_email(buyer_email):
        fail("Enter a valid buyer email.")
    if buyer_phone and not re.fullmatch(r"\d{10,15}", buyer_phone):
        fail("Enter a valid buyer phone.")
    if not buyer_address:
        fail("Buyer address is required.")
    if not STATE_CODE_RE.fullmatch(buyer_state_code):
        fail("Buyer state code is required (2-digit GST state code).")
    if buyer_gstin:
        if not GSTIN_RE.fullmatch(buyer_gstin):
            fail("Enter a valid buyer GSTIN or leave it blank.")
        gstin_state_prefix = buyer_gstin[:2]
        if not STATE_CODE_RE.fullmatch(gstin_state_prefix):
            fail("Buyer GSTIN has an invalid state code prefix.")
        if gstin_state_prefix != buyer_state_code:
            fail("Buyer GSTIN state prefix must match buyer state code.")
    if not STATE_CODE_RE.fullmatch(place_of_supply_state_code):
        fail("Place of supply state code is required (2-digit GST state code).")
    if not place_of_supply_name:
        place_of_supply_name = f"State {place_of_supply_state_code}"

    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        fail("At least one invoice item is required.")
    if len(raw_items) > 100:
        fail("Too many invoice items.")

    seller = DEMO_SELLER
    seller_state_code = seller["state_code"]
    tax_mode = "intra_cgst_sgst" if seller_state_code == place_of_supply_state_code else "inter_igst"

    items = []
    subtotal = 0
    discount_total = 0
    taxable_total = 0
    cgst_total = 0
    sgst_total = 0
    igst_total = 0
    tax_total = 0
    for raw in raw_items:
        item = _normalize_item(raw)
        gross = item["quantity"] * item["unit_price_paise"]
        taxable = item["taxable_value_paise"]
        tax = _calc_tax_paise(taxable, item["tax_rate_bps"])
        if tax_mode == "intra_cgst_sgst":
            cgst = tax // 2
            sgst = tax - cgst
            igst = 0
        else:
            cgst = 0
            sgst = 0
            igst = tax
        line_total = taxable + tax
        item.update({
            "line_subtotal_paise": gross,
            "line_tax_paise": tax,
            "line_total_paise": line_total,
            "cgst_paise": cgst,
            "sgst_paise": sgst,
            "igst_paise": igst,
        })
        items.append(item)
        subtotal += gross
        discount_total += item["discount_paise"]
        taxable_total += taxable
        cgst_total += cgst
        sgst_total += sgst
        igst_total += igst
        tax_total += tax

    total = taxable_total + tax_total
    if total <= 0:
        fail("Invoice total must be greater than zero.")

    issue_date = _issue_date(data.get("issueDate"))
    number = doc_number("HSP-RINV-DEMO")
    inv = one(
        conn,
        """
        insert into reseller_invoices (
          number, reseller_partner_id, created_by_user_id,
          buyer_name, buyer_email, buyer_phone, buyer_address, buyer_gstin, buyer_state_code,
          place_of_supply_state_code, place_of_supply_name,
          seller_name, seller_address, seller_gstin, seller_state_code,
          is_demo, demo_watermark, tax_mode,
          issue_date, currency, notes,
          taxable_value_paise, discount_paise, cgst_paise, sgst_paise, igst_paise, reverse_charge,
          subtotal_paise, tax_paise, total_paise, status
        ) values (
          :n, cast(:pid as uuid), cast(:uid as uuid),
          :bn, :be, :bp, :ba, :bg, :bsc,
          :posc, :posn,
          :sn, :sa, :sg, :ssc,
          true, :wm, :tm,
          :idate, 'INR', :notes,
          :taxable, :discount, :cgst, :sgst, :igst, :rc,
          :sub, :tax, :total, 'issued'
        )
        returning id::text, number, status, issue_date as "issueDate", total_paise as "totalPaise"
        """,
        n=number, pid=p["id"], uid=user.id,
        bn=buyer_name, be=buyer_email or None, bp=buyer_phone or None, ba=buyer_address, bg=buyer_gstin or None, bsc=buyer_state_code,
        posc=place_of_supply_state_code, posn=place_of_supply_name,
        sn=seller["name"], sa=seller["address"], sg=seller["gstin"], ssc=seller_state_code,
        wm=DEMO_WATERMARK, tm=tax_mode,
        idate=issue_date, notes=notes or None,
        taxable=taxable_total, discount=discount_total, cgst=cgst_total, sgst=sgst_total, igst=igst_total, rc=reverse_charge,
        sub=subtotal, tax=tax_total, total=total,
    )
    for item in items:
        run(
            conn,
            """
            insert into reseller_invoice_items (
              invoice_id, description, hsn_sac, uom, quantity, unit_price_paise, discount_paise, taxable_value_paise,
              tax_rate_bps, cgst_paise, sgst_paise, igst_paise, line_subtotal_paise, line_tax_paise, line_total_paise
            ) values (
              cast(:iid as uuid), :d, :hsn, :uom, :q, :u, :disc, :taxable,
              :r, :cgst, :sgst, :igst, :ls, :lt, :ltt
            )
            """,
            iid=inv["id"], d=item["description"], hsn=item["hsn_sac"], uom=item["uom"], q=item["quantity"], u=item["unit_price_paise"],
            disc=item["discount_paise"], taxable=item["taxable_value_paise"], r=item["tax_rate_bps"],
            cgst=item["cgst_paise"], sgst=item["sgst_paise"], igst=item["igst_paise"],
            ls=item["line_subtotal_paise"], lt=item["line_tax_paise"], ltt=item["line_total_paise"],
        )
    return inv


def list_reseller_invoices(conn: Connection, user) -> dict:
    p = _eligible_reseller(conn, user)
    rows = all_(
        conn,
        """
        select id::text, number, issue_date as "issueDate", status, buyer_name as "buyerName",
               buyer_email as "buyerEmail", buyer_phone as "buyerPhone",
               subtotal_paise as "subtotalPaise", discount_paise as "discountPaise",
               taxable_value_paise as "taxableValuePaise",
               tax_paise as "taxPaise", total_paise as "totalPaise",
               currency, created_at as "createdAt",
               is_demo as "isDemo", demo_watermark as "demoWatermark", tax_mode as "taxMode"
        from reseller_invoices
        where reseller_partner_id = cast(:pid as uuid)
        order by created_at desc, id desc
        """,
        pid=p["id"],
    )
    return {"invoices": rows}


def get_reseller_invoice(conn: Connection, user, invoice_id: str) -> dict:
    p = _eligible_reseller(conn, user)
    if not is_uuid(invoice_id):
        fail("Invoice not found.")
    inv = one(
        conn,
        """
        select id::text, number, issue_date as "issueDate", status,
               buyer_name as "buyerName", buyer_email as "buyerEmail", buyer_phone as "buyerPhone",
               buyer_address as "buyerAddress", buyer_gstin as "buyerGstin", buyer_state_code as "buyerStateCode",
               place_of_supply_state_code as "placeOfSupplyStateCode", place_of_supply_name as "placeOfSupplyName",
               seller_name as "sellerName", seller_address as "sellerAddress", seller_gstin as "sellerGstin", seller_state_code as "sellerStateCode",
               is_demo as "isDemo", demo_watermark as "demoWatermark", tax_mode as "taxMode",
               notes, currency,
               taxable_value_paise as "taxableValuePaise", discount_paise as "discountPaise",
               cgst_paise as "cgstPaise", sgst_paise as "sgstPaise", igst_paise as "igstPaise",
               reverse_charge as "reverseCharge",
               subtotal_paise as "subtotalPaise", tax_paise as "taxPaise", total_paise as "totalPaise",
               created_at as "createdAt"
        from reseller_invoices
        where id = cast(:id as uuid) and reseller_partner_id = cast(:pid as uuid)
        """,
        id=invoice_id, pid=p["id"],
    )
    if not inv:
        fail("Invoice not found.")
    items = all_(
        conn,
        """
        select id::text, description, hsn_sac as "hsnSac", uom, quantity, unit_price_paise as "unitPricePaise",
               discount_paise as "discountPaise", taxable_value_paise as "taxableValuePaise",
               tax_rate_bps as "taxRateBps",
               cgst_paise as "cgstPaise", sgst_paise as "sgstPaise", igst_paise as "igstPaise",
               line_subtotal_paise as "lineSubtotalPaise", line_tax_paise as "lineTaxPaise", line_total_paise as "lineTotalPaise"
        from reseller_invoice_items
        where invoice_id = cast(:id as uuid)
        order by id
        """,
        id=invoice_id,
    )
    return {"invoice": inv, "items": items}

# Backward-compatible aliases
list_invoices = list_reseller_invoices
create_invoice = create_reseller_invoice
get_invoice = get_reseller_invoice
