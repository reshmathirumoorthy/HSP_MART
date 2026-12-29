import uuid

import pytest

from conftest import login, make_user, sql


class _Fx:
    def __init__(self):
        self.token = uuid.uuid4().hex[:12]
        self.product = None
        self.user_emails = set()
        self.customer_ids = []
        self.order_ids = []
        self.order_numbers = []
        self.supplier_ids = []
        self.partner_ids = []
        self.grievance_numbers = []
        self.settlement_ids = []

    def track_user(self, email: str):
        if email:
            self.user_emails.add(email)
        return email

    def track_customer(self, cid):
        if cid is not None:
            self.customer_ids.append(str(cid))
        return cid

    def track_order(self, oid, number=None):
        if oid is not None:
            self.order_ids.append(str(oid))
        if number:
            self.order_numbers.append(str(number))
        return oid

    def track_supplier(self, sid):
        if sid is not None:
            self.supplier_ids.append(str(sid))
        return sid

    def track_partner(self, pid):
        if pid is not None:
            self.partner_ids.append(str(pid))
        return pid

    def track_grievance(self, number):
        if number:
            self.grievance_numbers.append(str(number))
        return number

    def track_settlement(self, sid):
        if sid is not None:
            self.settlement_ids.append(str(sid))
        return sid


def _cleanup(fx: _Fx):
    # Use direct engine for multi-row selects/deletes.
    from sqlalchemy import text
    from app.db import engine

    with engine().begin() as c:
        def all_ids(q, **p):
            return [str(r["id"]) for r in c.execute(text(q), p).mappings().all()]

        def run(q, **p):
            c.execute(text(q), p)

        g_ids = []
        if fx.grievance_numbers:
            g_ids = all_ids(
                "select id::text as id from grievances where number = any(cast(:ns as text[]))",
                ns=fx.grievance_numbers,
            )
        s_ids = list(fx.settlement_ids)
        if fx.partner_ids:
            s_ids += all_ids(
                "select id::text as id from deposit_settlements where partner_id = any(cast(:pids as uuid[]))",
                pids=fx.partner_ids,
            )
        s_ids = list(dict.fromkeys(s_ids))

        o_ids = list(fx.order_ids)
        if fx.order_numbers:
            o_ids += all_ids(
                "select id::text as id from orders where number = any(cast(:ns as text[]))",
                ns=fx.order_numbers,
            )
        o_ids = list(dict.fromkeys(o_ids))

        c_ids = list(dict.fromkeys(fx.customer_ids))
        sup_ids = list(dict.fromkeys(fx.supplier_ids))
        p_ids = list(dict.fromkeys(fx.partner_ids))
        user_emails = list(dict.fromkeys(fx.user_emails))
        po_ids = list(dict.fromkeys(getattr(fx, "po_ids", [])))
        payment_ids = list(dict.fromkeys(getattr(fx, "payment_ids", [])))
        shipment_ids = list(dict.fromkeys(getattr(fx, "shipment_ids", [])))

        user_ids = []
        if user_emails:
            user_ids = all_ids("select id::text as id from users where email = any(cast(:es as text[]))", es=user_emails)
        if sup_ids:
            user_ids += all_ids(
                "select user_id::text as id from suppliers where id = any(cast(:ids as uuid[])) and user_id is not null",
                ids=sup_ids,
            )
        if p_ids:
            user_ids += all_ids(
                "select user_id::text as id from partners where id = any(cast(:ids as uuid[])) and user_id is not null",
                ids=p_ids,
            )
        user_ids = list(dict.fromkeys([uid for uid in user_ids if uid]))

        # Audit/notifications/sessions/otps for test-owned entities/users.
        if g_ids:
            run(
                "delete from notifications where payload->>'grievance' in (select number from grievances where id = any(cast(:ids as uuid[])))",
                ids=g_ids,
            )
            run("delete from audit_events where entity = 'grievance' and entity_id = any(cast(:ids as text[]))", ids=g_ids)
        if s_ids:
            run(
                "delete from audit_events where entity = 'deposit_settlement' and entity_id = any(cast(:ids as text[]))",
                ids=s_ids,
            )
        if o_ids:
            run("delete from audit_events where entity = 'order' and entity_id = any(cast(:ids as text[]))", ids=o_ids)
            run(
                "delete from notifications where payload->>'orderNumber' in (select number from orders where id = any(cast(:ids as uuid[])))",
                ids=o_ids,
            )
            run(
                "delete from notifications where payload->>'order' in (select number from orders where id = any(cast(:ids as uuid[])))",
                ids=o_ids,
            )
        if p_ids:
            run("delete from audit_events where entity = 'partner' and entity_id = any(cast(:ids as text[]))", ids=p_ids)
            run(
                "delete from audit_events where entity = 'franchise_territory' and entity_id in (select id::text from franchise_territories where partner_id = any(cast(:ids as uuid[])))",
                ids=p_ids,
            )
            run("delete from franchise_territories where partner_id = any(cast(:ids as uuid[]))", ids=p_ids)
        if sup_ids:
            run("delete from audit_events where entity = 'supplier' and entity_id = any(cast(:ids as text[]))", ids=sup_ids)
        if user_ids:
            run("delete from audit_events where actor_id = any(cast(:ids as uuid[]))", ids=user_ids)
            run("delete from audit_events where entity = 'user' and entity_id = any(cast(:ids as text[]))", ids=user_ids)
            run("delete from sessions where user_id = any(cast(:ids as uuid[]))", ids=user_ids)
        if user_emails:
            run("delete from otp_codes where identifier = any(cast(:es as text[]))", es=user_emails)
            run("delete from notifications where recipient = any(cast(:es as text[]))", es=user_emails)

        # Domain records in FK-safe order.
        if g_ids:
            run("delete from grievances where id = any(cast(:ids as uuid[]))", ids=g_ids)
        if s_ids:
            run("delete from deposit_settlements where id = any(cast(:ids as uuid[]))", ids=s_ids)
        if shipment_ids:
            run("delete from shipments where id = any(cast(:ids as uuid[]))", ids=shipment_ids)
        if payment_ids:
            run("delete from payments where id = any(cast(:ids as uuid[]))", ids=payment_ids)
        if po_ids:
            run("delete from purchase_orders where id = any(cast(:ids as uuid[]))", ids=po_ids)
        if o_ids:
            run("delete from shipments where order_id = any(cast(:ids as uuid[]))", ids=o_ids)
            run("delete from payments where order_id = any(cast(:ids as uuid[]))", ids=o_ids)
            run("delete from purchase_orders where order_id = any(cast(:ids as uuid[]))", ids=o_ids)
            run("delete from order_lines where order_id = any(cast(:ids as uuid[]))", ids=o_ids)
            run("delete from orders where id = any(cast(:ids as uuid[]))", ids=o_ids)
        if c_ids:
            run("delete from customers where id = any(cast(:ids as uuid[]))", ids=c_ids)
        if p_ids:
            run("delete from partners where id = any(cast(:ids as uuid[]))", ids=p_ids)
        if sup_ids:
            run("delete from suppliers where id = any(cast(:ids as uuid[]))", ids=sup_ids)
        if user_ids:
            run("delete from users where id = any(cast(:ids as uuid[]))", ids=user_ids)
        if fx.product and fx.product.get("id"):
            run("delete from order_lines where product_id = :id", id=fx.product["id"])
            run("delete from products where id = :id and sku = :sku", id=fx.product["id"], sku=fx.product["sku"])


@pytest.fixture
def fx():
    state = _Fx()
    try:
        yield state
    finally:
        _cleanup(state)


@pytest.fixture
def admin(fx):
    email = fx.track_user(make_user("hsp_admin"))
    return login(email)


def _create_product(fx: _Fx):
    token = uuid.uuid4().hex[:10]
    product = {
        "id": f"grdep-product-{token}",
        "sku": f"GRDEP-{token.upper()}",
        "slug": f"grdep-product-{token}",
        "name": f"GRDEP Product {token}",
    }
    sql(
        """insert into products (id, sku, slug, name, division, budget_band, category_slug, price_paise, gst_rate_bps, active)
           values (:id, :sku, :slug, :name, 'corporate', 'under_500', 'stationery', 42000, 1800, true)""",
        **product,
    )
    fx.product = product
    return product


def _customer_order(fx: _Fx, email: str, partner_id=None) -> str:
    product = fx.product or _create_product(fx)
    number = f"O-GR-{uuid.uuid4().hex[:8].upper()}"
    c = sql(
        """insert into customers (kind, name, email, dedupe_key)
           values ('individual', 'Gr Buyer', :e, :e) returning id""",
        e=email,
    )
    fx.track_customer(c["id"])
    o = sql(
        """insert into orders (number, customer_id, partner_id, status, subtotal_paise, gst_paise, total_paise, paid_paise)
           values (:n, :c, cast(:p as uuid), 'dispatched', 42000, 7560, 49560, 49560) returning id""",
        n=number,
        c=c["id"],
        p=partner_id,
    )
    fx.track_order(o["id"], number)
    sql(
        """insert into order_lines (order_id, product_id, quantity, unit_price_paise, gst_rate_bps)
           values (:o, :p, 1, 42000, 1800)""",
        o=o["id"],
        p=product["id"],
    )
    return number


def _supplier_with_po(fx: _Fx, admin_client, number: str):
    email = fx.track_user(make_user("supplier"))
    s = admin_client.post(
        "/api/admin/suppliers",
        json={"name": f"Gr Supplier {uuid.uuid4().hex[:6]}", "city": "Pune", "loginEmail": email},
    ).json()
    fx.track_supplier(s["id"])
    po_number = f"PO-GR-{uuid.uuid4().hex[:6]}"
    po = sql(
        """insert into purchase_orders (number, order_id, supplier_id, total_cost_paise)
           select :pn, id, cast(:s as uuid), 30000 from orders where number = :n
           returning id::text as id""",
        pn=po_number,
        s=s["id"],
        n=number,
    )
    fx.po_ids = getattr(fx, "po_ids", [])
    if po and po.get("id"):
        fx.po_ids.append(str(po["id"]))
    return s["id"], email


def test_grievance_lifecycle(admin, fx):
    email = fx.track_user(make_user("customer"))
    customer = login(email)
    number = _customer_order(fx, email)
    stranger = login(fx.track_user(make_user("customer")))
    assert stranger.post(f"/api/my/orders/{number}/grievances", json={"category": "damaged", "description": "Box arrived crushed"}).status_code == 400
    assert customer.post(f"/api/my/orders/{number}/grievances", json={"category": "damaged", "description": "short"}).status_code == 400
    r = customer.post(f"/api/my/orders/{number}/grievances", json={"category": "damaged", "description": "Two bottles arrived dented"})
    assert r.status_code == 200, r.text
    gr = fx.track_grievance(r.json()["number"])
    dup = customer.post(f"/api/my/orders/{number}/grievances", json={"category": "damaged", "description": "Again, dented bottles"})
    assert dup.status_code == 400
    assert customer.get(f"/api/my/orders/{number}").json()["grievances"][0]["status"] == "open"

    supplier_id, supplier_email = _supplier_with_po(fx, admin, number)
    other = admin.post("/api/admin/suppliers", json={"name": f"Other {uuid.uuid4().hex[:6]}"}).json()
    fx.track_supplier(other["id"])
    assert admin.post(f"/api/admin/grievances/{gr}/assign", json={"supplierId": other["id"]}).status_code == 400
    assert admin.post(f"/api/admin/grievances/{gr}/assign", json={"supplierId": supplier_id}).status_code == 200

    supplier = login(supplier_email)
    listed = supplier.get("/api/supplier/dashboard").json()["grievances"]
    assert listed[0]["number"] == gr and "customer" not in listed[0]
    assert supplier.post(f"/api/supplier/grievances/{gr}/respond", json={"note": "Replacement bottles dispatched today"}).status_code == 200

    assert admin.post(f"/api/admin/grievances/{gr}/close").status_code == 400
    assert admin.post(f"/api/admin/grievances/{gr}/resolve", json={"resolution": "Replacement delivered", "creditNote": "CN-NOPE"}).status_code == 400
    assert admin.post(f"/api/admin/grievances/{gr}/resolve", json={"resolution": "Replacement delivered and confirmed"}).status_code == 200
    assert admin.post(f"/api/admin/grievances/{gr}/close").status_code == 200
    row = next(g for g in admin.get("/api/admin/grievances").json() if g["number"] == gr)
    assert row["status"] == "closed" and row["supplierNote"].startswith("Replacement")
    n = sql("select count(*)::int as n from audit_events where entity = 'grievance' and entity_id = (select id::text from grievances where number = :g)", g=gr)
    assert n["n"] == 5
    assert sql("select count(*)::int as n from notifications where template = 'grievance.resolved' and payload->>'grievance' = :g", g=gr)["n"] >= 1


def test_partner_can_raise_on_attributed_order_only(admin, fx):
    pemail = fx.track_user(make_user("associate"))
    u = sql("select id from users where email = :e", e=pemail)
    p = sql(
        """insert into partners (user_id, code, type, status, kyc_verified_at) values (:u, :c, 'associate', 'active', now())
           returning id::text""",
        u=u["id"],
        c=f"HSP-A-{uuid.uuid4().hex[:6]}",
    )
    fx.track_partner(p["id"])
    mine = _customer_order(fx, fx.track_user(f"pc-{uuid.uuid4().hex[:6]}@hsp.test"), p["id"])
    theirs = _customer_order(fx, fx.track_user(f"pc-{uuid.uuid4().hex[:6]}@hsp.test"))
    partner = login(pemail)
    assert partner.post(f"/api/my/orders/{theirs}/grievances", json={"category": "delay", "description": "Customer says it is late"}).status_code == 400
    r = partner.post(f"/api/my/orders/{mine}/grievances", json={"category": "delay", "description": "Customer says it is late"})
    assert r.status_code == 200
    fx.track_grievance(r.json()["number"])
    assert [g["orderNumber"] for g in partner.get("/api/partner/grievances").json()] == [mine]


def _franchise(fx: _Fx, deposit: int, status: str = "suspended") -> str:
    email = fx.track_user(make_user("franchise"))
    u = sql("select id from users where email = :e", e=email)
    p = sql(
        """insert into partners (user_id, code, type, status, kyc_verified_at, security_deposit_paise)
           values (:u, :c, 'franchise', cast(:s as partner_status), now(), :d) returning id::text""",
        u=u["id"],
        c=f"HSP-F-{uuid.uuid4().hex[:6]}",
        s=status,
        d=deposit,
    )
    fx.track_partner(p["id"])
    return p["id"]


def test_deposit_settlement_maker_checker(fx):
    maker = login(fx.track_user(make_user("hsp_finance")))
    checker = login(fx.track_user(make_user("hsp_finance")))
    active = _franchise(fx, 5_000_000, "active")
    assert maker.post(f"/api/admin/partners/{active}/deposit-settlement", json={"reason": "Agreement ended by mutual consent"}).status_code == 400
    pid = _franchise(fx, 5_000_000)
    too_much = maker.post(
        f"/api/admin/partners/{pid}/deposit-settlement",
        json={"reason": "Agreement ended by mutual consent", "deductions": [{"reason": "Damaged demo kits", "amountPaise": 6_000_000}]},
    )
    assert too_much.status_code == 400
    r = maker.post(
        f"/api/admin/partners/{pid}/deposit-settlement",
        json={"reason": "Agreement ended by mutual consent", "deductions": [{"reason": "Damaged demo kits", "amountPaise": 500_000}]},
    )
    assert r.status_code == 200, r.text
    s = next(x for x in maker.get("/api/admin/partners").json()["settlements"] if x["number"] == r.json()["number"])
    fx.track_settlement(s["id"])
    assert s["refundPaise"] == 4_500_000 and s["status"] == "pending"
    assert maker.post(f"/api/admin/partners/{pid}/deposit", json={"depositPaise": 1}).status_code == 400
    assert maker.post(f"/api/admin/deposit-settlements/{s['id']}/decide", json={"approve": True, "payoutReference": "UTR1"}).status_code == 400
    assert checker.post(f"/api/admin/deposit-settlements/{s['id']}/decide", json={"approve": True}).status_code == 400
    assert checker.post(f"/api/admin/deposit-settlements/{s['id']}/decide", json={"approve": True, "payoutReference": "UTR123"}).status_code == 200
    p = sql("select security_deposit_paise, status::text as status from partners where id = cast(:id as uuid)", id=pid)
    assert p["security_deposit_paise"] == 0 and p["status"] == "terminated"


def test_insights_include_new_measures(admin, fx):
    d = admin.get("/api/admin/insights").json()
    for k in ("advances", "grievances", "forecast", "franchises", "suppliers"):
        assert k in d
    assert set(d["advances"]) == {"orders", "advancesPaise"}
    for f in d["forecast"]:
        assert len(f["forecast"]) == 3


def test_tally_books_advances_as_liability_until_dispatch(fx):
    fin = login(fx.track_user(make_user("hsp_finance")))
    number = f"O-ADV-{uuid.uuid4().hex[:8].upper()}"
    email = fx.track_user(f"adv-{uuid.uuid4().hex[:6]}@hsp.test")
    c = sql(
        """insert into customers (kind, name, email, dedupe_key) values ('organisation', 'Advance Co', :e, :e) returning id""",
        e=email,
    )
    fx.track_customer(c["id"])
    o = sql(
        """insert into orders (number, customer_id, status, subtotal_paise, gst_paise, total_paise, paid_paise)
           values (:n, :c, 'production_approved', 100000, 18000, 118000, 59000) returning id""",
        n=number,
        c=c["id"],
    )
    fx.track_order(o["id"], number)
    pid = f"pay_{uuid.uuid4().hex[:10]}"
    pay = sql(
        """insert into payments (order_id, provider_payment_id, amount_paise, status, created_at)
           values (:o, :p, 59000, 'captured', now() - interval '2 days') returning id::text as id""",
        o=o["id"],
        p=pid,
    )
    fx.payment_ids = getattr(fx, "payment_ids", [])
    if pay and pay.get("id"):
        fx.payment_ids.append(str(pay["id"]))
    xml = fin.get("/api/admin/exports/tally").text
    receipt = xml.split(f"RCPT-{pid}")[1].split("</VOUCHER>")[0]
    assert "Customer Advances" in receipt and "590.00" in receipt
    assert f"<VOUCHERNUMBER>{number}</VOUCHERNUMBER>" not in xml  # no sale before dispatch

    sql("update orders set status = 'dispatched' where id = :o", o=o["id"])
    ship = sql(
        "insert into shipments (order_id, courier, tracking_number, dispatched_at) values (:o, 'Delhivery', 'T1', now()) returning id::text as id",
        o=o["id"],
    )
    fx.shipment_ids = getattr(fx, "shipment_ids", [])
    if ship and ship.get("id"):
        fx.shipment_ids.append(str(ship["id"]))
    xml = fin.get("/api/admin/exports/tally").text
    assert f"<VOUCHERNUMBER>{number}</VOUCHERNUMBER>" in xml
    adjust = xml.split(f"ADV-{number}")[1].split("</VOUCHER>")[0]
    assert "Customer Advances" in adjust and "Advance Co" in adjust and "590.00" in adjust
