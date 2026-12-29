"""Customer (/my), partner (/partner, /join) and supplier (/supplier) portal APIs."""
from typing import Literal
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import Connection
from ..auth import PARTNER_ROLES, CurrentUser, require_roles, require_user
from ..db import all_, get_conn, one
from ..errors import CommerceError, fail
from ..serialize import camel
from ..services import ai, files, franchise_onboarding, franchise_operations, grievances, partners, payments, quotes, reseller_invoice_pdf, reseller_invoices, territories, suppliers as sup
from ..services.common import amount_due, customer_owns, is_uuid, net_paid, partner_for_user, supplier_for_user
from ..services.pricing import advance_due
from ..services.razorpay import live as razorpay_live

router = APIRouter(prefix="/api", tags=["portals"])
PARTNER = require_roles(*PARTNER_ROLES)
FRANCHISE = require_roles("franchise")
RESELLER = require_roles("reseller")
SUPPLIER = require_roles("supplier")
OK = {"ok": True}


# ── Customer: quotes and orders ──

@router.get("/my/quotes/{number}")
def my_quote(number: str, user: CurrentUser = Depends(require_user), conn: Connection = Depends(get_conn, scope="function")):
    q = one(conn, "select *, status::text as status from quotations where number = :n", n=number)
    if not q or q["status"] not in ("sent", "accepted", "expired") or not customer_owns(conn, user, q["customer_id"]):
        raise HTTPException(404, "Quote not found.")
    lines = all_(conn, """select l.id::text, p.name, p.sku, l.quantity, l.unit_price_paise, l.gst_rate_bps, l.branding
                          from quotation_lines l join products p on p.id = l.product_id where l.quotation_id = :id""", id=q["id"])
    order = one(conn, "select number from orders where quotation_id = :id", id=q["id"])
    q = {k: v for k, v in q.items() if k not in ("commission_paise", "contribution_bps", "below_minimum", "exception_reason", "created_by", "approved_by")}
    q["advance_due_paise"] = advance_due(q["total_paise"])
    q["order_number"] = order["number"] if order else None
    return camel({"quote": q, "lines": lines})


@router.post("/my/quotes/{number}/accept")
def accept(number: str, user: CurrentUser = Depends(require_user), conn: Connection = Depends(get_conn, scope="function")):
    return {"orderNumber": quotes.accept_quote(conn, user, number)["number"]}


@router.get("/my/orders/{number}")
def my_order(number: str, user: CurrentUser = Depends(require_user), conn: Connection = Depends(get_conn, scope="function")):
    o = one(conn, "select *, status::text as status from orders where number = :n", n=number)
    if not o or not customer_owns(conn, user, o["customer_id"]):
        raise HTTPException(404, "Order not found.")
    pending = one(conn, """select provider_order_id, amount_paise from payments where order_id = :id and status = 'created'
                           order by created_at desc limit 1""", id=o["id"])
    order = {k: v for k, v in o.items() if k not in ("partner_id",)}
    order["amount_due_paise"] = amount_due(o)
    order["advance_due_paise"] = advance_due(amount_due(o))
    order["net_paid_paise"] = net_paid(o)
    order["balance_paise"] = amount_due(o) - net_paid(o)
    return camel({
        "order": order, "pending": pending, "razorpayLive": razorpay_live(),
        "lines": all_(conn, """select l.id::text, p.name, p.sku, l.quantity, l.credited_quantity, l.unit_price_paise, l.gst_rate_bps,
                                      l.personalisation is not null as personalised
                               from order_lines l join products p on p.id = l.product_id where l.order_id = :id order by p.name""", id=o["id"]),
        "creditNotes": all_(conn, """select number, reason, total_paise, refund_paise, refund_status, created_at from credit_notes
                                     where order_id = :id and status = 'approved' order by created_at""", id=o["id"]),
        "files": all_(conn, """select id::text, kind, filename, review_status, review_note, created_at from files
                               where entity = 'order' and entity_id = :id order by created_at desc""", id=str(o["id"])),
        "shipments": all_(conn, """select courier, tracking_number, city, dispatched_at, delivered_at from shipments
                                   where order_id = :id order by tracking_number""", id=o["id"]),
        "grievances": [{k: g[k] for k in ("number", "category", "description", "status", "resolution", "due_at", "created_at")}
                       for g in grievances.for_order(conn, o["id"])],
        "grievanceCategories": list(grievances.CATEGORIES),
    })


class GrievanceIn(BaseModel):
    category: str
    description: str


@router.post("/my/orders/{number}/grievances")
def raise_grievance(number: str, body: GrievanceIn, user: CurrentUser = Depends(require_user), conn: Connection = Depends(get_conn, scope="function")):
    return {"number": grievances.raise_grievance(conn, user, number, category=body.category, description=body.description)["number"]}


class PayIn(BaseModel):
    kind: Literal["advance", "balance"]


@router.post("/my/orders/{number}/pay")
def pay(number: str, body: PayIn, user: CurrentUser = Depends(require_user), conn: Connection = Depends(get_conn, scope="function")):
    payments.start_payment(conn, user, number, body.kind)
    return OK


@router.post("/my/orders/{number}/artwork")
def upload_artwork(number: str, file: UploadFile = File(...), user: CurrentUser = Depends(require_user),
                   conn: Connection = Depends(get_conn, scope="function")):
    data = file.file.read(10 * 1024 * 1024 + 1)
    return files.upload_artwork(conn, user, number, file.filename or "upload", data)


# ── Partner onboarding & portal ──

@router.get("/partner/me")
def partner_me(user: CurrentUser = Depends(require_user), conn: Connection = Depends(get_conn, scope="function")):
    p = partner_for_user(conn, user.id)
    partner = None
    if p:
        partner = {k: p[k] for k in ("id", "code", "type", "status", "city", "commission_bps", "service_fee_bps", "gstin")}
        partner["kyc_verified_at"] = p.get("kyc_verified_at")
        partner["rejection_reason"] = p.get("rejection_reason")
        partner["gstin_verification_status"] = p.get("gstin_verification_status")
        partner["gstin_verified_at"] = p.get("gstin_verified_at")
        partner["gstin_verification_note"] = p.get("gstin_verification_note")
    return camel({"partner": partner, "agreementVersion": partners.AGREEMENT_VERSION})


# ── Franchise onboarding & business profile (own data only) ──

@router.get("/partner/onboarding")
def partner_onboarding(user: CurrentUser = Depends(FRANCHISE), conn: Connection = Depends(get_conn, scope="function")):
    return camel(franchise_onboarding.overview(conn, user))


class OnboardingProfileIn(BaseModel):
    businessName: str = ""
    contactName: str = ""
    contactEmail: str = ""
    contactPhone: str = ""
    businessAddress: str = ""
    city: str = ""
    state: str = ""
    businessDistrict: str = ""
    businessPostalCode: str = ""


@router.post("/partner/onboarding/profile")
def partner_onboarding_profile(body: OnboardingProfileIn, user: CurrentUser = Depends(FRANCHISE),
                               conn: Connection = Depends(get_conn, scope="function")):
    return camel(franchise_onboarding.update_profile(conn, user, {
        "business_name": body.businessName,
        "contact_name": body.contactName,
        "contact_email": body.contactEmail,
        "contact_phone": body.contactPhone,
        "business_address": body.businessAddress,
        "city": body.city,
        "state": body.state,
        "business_district": body.businessDistrict,
        "business_postal_code": body.businessPostalCode,
    }))


@router.post("/partner/onboarding/agreement")
def partner_onboarding_agreement(user: CurrentUser = Depends(FRANCHISE),
                                 conn: Connection = Depends(get_conn, scope="function")):
    return camel(franchise_onboarding.accept_agreement(conn, user))


@router.post("/partner/onboarding/documents")
def partner_onboarding_document(documentType: str = Form(...), file: UploadFile = File(...),
                                user: CurrentUser = Depends(FRANCHISE),
                                conn: Connection = Depends(get_conn, scope="function")):
    data = file.file.read(10 * 1024 * 1024 + 1)
    row = files.upload_franchise_document(conn, user, documentType, file.filename or "upload", data)
    return camel({"document": row})


# ── Franchise territories and operations (own data only) ──

@router.get("/partner/territories")
def partner_territories(user: CurrentUser = Depends(FRANCHISE), conn: Connection = Depends(get_conn, scope="function")):
    p = partner_for_user(conn, user.id)
    if not p or p["type"] != "franchise":
        return camel({"partner": None, "territories": []})
    return camel({
        "partner": {"id": str(p["id"]), "code": p["code"], "status": p["status"]},
        "territories": territories.for_partner(conn, str(p["id"])),
    })


def _order_status_filter(status: str | None):
    return franchise_operations.parse_status(status, franchise_operations.ORDER_STATUSES, "status")


def _commission_status_filter(status: str | None):
    return franchise_operations.parse_status(status, franchise_operations.COMMISSION_STATUSES, "status")


@router.get("/partner/operations/overview")
def partner_operations_overview(territoryId: str | None = None, dateFrom: str | None = None,
                                dateTo: str | None = None, user: CurrentUser = Depends(FRANCHISE),
                                conn: Connection = Depends(get_conn, scope="function")):
    return camel(franchise_operations.own_overview(
        conn,
        user,
        territory_id=territoryId,
        date_from=franchise_operations.parse_date(dateFrom, "dateFrom"),
        date_to=franchise_operations.parse_date(dateTo, "dateTo"),
    ))


@router.get("/partner/operations/orders")
def partner_operations_orders(status: str | None = None, territoryId: str | None = None,
                              dateFrom: str | None = None, dateTo: str | None = None,
                              search: str | None = None, limit: str | None = None,
                              user: CurrentUser = Depends(FRANCHISE),
                              conn: Connection = Depends(get_conn, scope="function")):
    return camel(franchise_operations.own_orders(
        conn,
        user,
        status=_order_status_filter(status),
        territory_id=territoryId,
        date_from=franchise_operations.parse_date(dateFrom, "dateFrom"),
        date_to=franchise_operations.parse_date(dateTo, "dateTo"),
        search=search,
        limit=limit,
    ))


@router.get("/partner/operations/orders/{number}")
def partner_operations_order_detail(number: str, user: CurrentUser = Depends(FRANCHISE),
                                    conn: Connection = Depends(get_conn, scope="function")):
    detail = franchise_operations.own_order_detail(conn, user, number)
    if not detail:
        raise HTTPException(404, "Order not found.")
    return camel(detail)


@router.get("/partner/operations/commissions")
def partner_operations_commissions(status: str | None = None, territoryId: str | None = None,
                                   dateFrom: str | None = None, dateTo: str | None = None,
                                   orderNumber: str | None = None, limit: str | None = None,
                                   user: CurrentUser = Depends(FRANCHISE),
                                   conn: Connection = Depends(get_conn, scope="function")):
    return camel(franchise_operations.own_commissions(
        conn,
        user,
        status=_commission_status_filter(status),
        territory_id=territoryId,
        date_from=franchise_operations.parse_date(dateFrom, "dateFrom"),
        date_to=franchise_operations.parse_date(dateTo, "dateTo"),
        order_number=orderNumber,
        limit=limit,
    ))


class ApplyIn(BaseModel):
    type: Literal["associate", "franchise", "reseller"] = "associate"
    city: str = ""
    state: str = ""
    pan: str = ""
    ifsc: str = ""
    accountLast4: str = ""
    gstin: str = ""
    acceptAgreement: bool = False
    applicantKind: Literal["individual", "business"] = "individual"
    businessName: str = ""
    contactEmail: str = ""
    contactPhone: str = ""
    businessAddress: str = ""


@router.post("/partner/apply")
def apply(body: ApplyIn, user: CurrentUser = Depends(require_user), conn: Connection = Depends(get_conn, scope="function")):
    return partners.apply_as_partner(
        conn, user, type=body.type, city=body.city, state=body.state, pan=body.pan, ifsc=body.ifsc,
        account_last4=body.accountLast4, gstin=body.gstin, accept_agreement=body.acceptAgreement,
        applicant_kind=body.applicantKind, business_name=body.businessName, contact_email=body.contactEmail,
        contact_phone=body.contactPhone, business_address=body.businessAddress,
    )


def _my_partner(conn, user):
    return partner_for_user(conn, user.id)


@router.get("/partner/dashboard")
def partner_dashboard(user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    p = _my_partner(conn, user)
    if not p:
        return {"partner": None}
    totals, rows = partners.ledger_totals(conn, str(p["id"]))
    numbers = {r["id"]: r["number"] for r in all_(conn, "select id::text, number from orders where id = any(cast(:ids as uuid[]))",
                                                  ids=[r["order_id"] for r in rows])} if rows else {}
    for r in rows:
        r["order_number"] = numbers.get(r["order_id"])
    return camel({"partner": {k: p[k] for k in ("id", "code", "type", "status", "city", "commission_bps", "service_fee_bps")},
                  "totals": totals, "rows": rows,
                  "leads": one(conn, "select count(*)::int as n from leads where partner_id = :p", p=p["id"])["n"]})


@router.get("/partner/leads")
def partner_leads(user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    p = _my_partner(conn, user)
    if not p:
        return {"partner": None, "leads": []}
    return camel({"partner": {"code": p["code"], "status": p["status"]},
                  "leads": all_(conn, """select l.id::text, l.status::text as status, l.source, l.protection_expires_at, l.created_at,
                                                c.id::text as customer_id, c.name, c.email, c.kind
                                         from leads l join customers c on c.id = l.customer_id
                                         where l.partner_id = :p order by l.created_at desc""", p=p["id"])})


class LeadIn(BaseModel):
    name: str
    email: str
    kind: Literal["organisation", "individual"] = "organisation"
    source: str = ""


@router.post("/partner/leads")
def register_lead(body: LeadIn, user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    return partners.register_lead(conn, user, name=body.name, email=body.email, kind=body.kind, source=body.source)


@router.get("/partner/quotes")
def partner_quotes(user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    p = _my_partner(conn, user)
    if not p:
        return {"partner": None, "leads": [], "quotes": []}
    return camel({
        "partner": {"code": p["code"], "status": p["status"]},
        "leads": all_(conn, """select c.id::text, c.name from leads l join customers c on c.id = l.customer_id
                               where l.partner_id = :p and l.protection_expires_at > now()""", p=p["id"]),
        "quotes": all_(conn, """select q.number, q.status::text as status, q.total_paise, q.commission_paise, q.valid_until, q.created_at,
                                       c.name as customer
                                from quotations q join customers c on c.id = q.customer_id
                                where q.partner_id = :p order by q.created_at desc""", p=p["id"]),
    })


class PartnerQuoteIn(BaseModel):
    customerId: str
    lines: str


@router.post("/partner/quotes")
def partner_quote(body: PartnerQuoteIn, user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    p = _my_partner(conn, user) or fail("No partner profile.")
    c = one(conn, "select * from customers where id = cast(:id as uuid)", id=body.customerId) if is_uuid(body.customerId) else None
    if not c:
        fail("Choose one of your leads.")
    q = quotes.create_quote(conn, user, customer={"name": c["name"], "email": c["email"], "kind": c["kind"]},
                            lines=quotes.parse_lines(body.lines, allow_price=False), partner_id=str(p["id"]))
    return {"number": q["number"]}


@router.post("/partner/quotes/{number}/send")
def partner_send(number: str, user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    p = _my_partner(conn, user)
    q = one(conn, "select partner_id from quotations where number = :n", n=number)
    if not q or not p or q["partner_id"] != p["id"]:
        fail("Quote not found.")
    quotes.send_quote(conn, user, number)
    return OK


@router.get("/partner/coach")
def partner_coach(user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    p = _my_partner(conn, user)
    return ai.sales_coach(conn, str(p["id"])) if p else {"followUps": [], "upcoming": [], "messages": {"en": "", "hi": ""}}


# ── Supplier portal ──

@router.get("/supplier/dashboard")
def supplier_dashboard(user: CurrentUser = Depends(SUPPLIER), conn: Connection = Depends(get_conn, scope="function")):
    s = supplier_for_user(conn, user.id)
    if not s:
        return {"supplier": None}
    return camel({
        "supplier": {"id": str(s["id"]), "name": s["name"], "status": s["status"], "city": s["city"]},
        "purchaseOrders": all_(conn, """select po.id::text, po.number, po.status, po.total_cost_paise, po.created_at, o.number as order_number
                                        from purchase_orders po join orders o on o.id = po.order_id
                                        where po.supplier_id = :s order by po.created_at desc""", s=s["id"]),
        "rates": all_(conn, """select r.id::text, p.sku, p.name, r.cost_paise, r.lead_time_days, r.stock_quantity
                               from supplier_rates r join products p on p.id = r.product_id where r.supplier_id = :s order by p.sku""", s=s["id"]),
        "grievances": grievances.for_supplier(conn, s["id"]),
    })


class SupplierResponseIn(BaseModel):
    note: str


@router.post("/supplier/grievances/{number}/respond")
def supplier_respond(number: str, body: SupplierResponseIn, user: CurrentUser = Depends(SUPPLIER), conn: Connection = Depends(get_conn, scope="function")):
    grievances.supplier_respond(conn, user, number, body.note)
    return OK


@router.get("/partner/grievances")
def partner_grievances(user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    p = _my_partner(conn, user)
    return camel([{k: g[k] for k in ("number", "order_number", "category", "description", "status", "resolution", "due_at", "overdue")}
                  for g in grievances.for_partner(conn, p["id"])])


class ResellerInvoiceItemIn(BaseModel):
    description: str
    hsnSac: str = ""
    uom: str = "NOS"
    quantity: int
    unitPricePaise: int
    discountPaise: int = 0
    taxRateBps: int = 0


class ResellerInvoiceCreateIn(BaseModel):
    buyerName: str
    buyerEmail: str = ""
    buyerPhone: str = ""
    buyerAddress: str = ""
    buyerGstin: str = ""
    buyerStateCode: str = ""
    placeOfSupplyStateCode: str = ""
    placeOfSupplyName: str = ""
    issueDate: str
    notes: str = ""
    reverseCharge: bool = False
    items: list[ResellerInvoiceItemIn]


@router.get("/partner/invoices")
def partner_invoices(user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    return camel(reseller_invoices.list_reseller_invoices(conn, user))


@router.post("/partner/invoices")
def partner_create_invoice(body: ResellerInvoiceCreateIn, user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    payload = body.model_dump()
    payload["items"] = [i.model_dump() for i in body.items]
    return camel(reseller_invoices.create_reseller_invoice(conn, user, payload))


@router.get("/partner/invoices/{invoice_id}")
def partner_invoice(invoice_id: str, user: CurrentUser = Depends(PARTNER), conn: Connection = Depends(get_conn, scope="function")):
    return camel(reseller_invoices.get_reseller_invoice(conn, user, invoice_id))


@router.get("/partner/invoices/{invoice_id}/pdf")
def partner_invoice_pdf(invoice_id: str, user: CurrentUser = Depends(RESELLER), conn: Connection = Depends(get_conn, scope="function")):
    try:
        reseller_invoices._eligible_reseller(conn, user)
    except CommerceError as e:
        raise HTTPException(403, str(e))
    try:
        data = reseller_invoices.get_reseller_invoice(conn, user, invoice_id)
    except CommerceError:
        raise HTTPException(404, "Invoice not found.")
    pdf_bytes = reseller_invoice_pdf.render_reseller_invoice_pdf(data["invoice"], data["items"])
    filename = reseller_invoice_pdf.safe_pdf_filename(data["invoice"].get("number"))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/supplier/purchase-orders/{po_id}/acknowledge")
def acknowledge(po_id: str, user: CurrentUser = Depends(SUPPLIER), conn: Connection = Depends(get_conn, scope="function")):
    sup.acknowledge_purchase_order(conn, user, po_id)
    return OK


class StockIn(BaseModel):
    stock: int


@router.post("/supplier/rates/{rate_id}/stock")
def stock(rate_id: str, body: StockIn, user: CurrentUser = Depends(SUPPLIER), conn: Connection = Depends(get_conn, scope="function")):
    sup.update_supplier_stock(conn, user, rate_id, body.stock)
    return OK
