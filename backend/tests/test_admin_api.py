import uuid

import pytest
from conftest import login, make_user, sql
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import engine
from app.main import app


class _Fx:
    """Function-scoped ownership record. Only exact, test-created identifiers are stored."""

    def __init__(self):
        self.token = uuid.uuid4().hex[:12]
        self.product = None
        self.admin_email = None
        self.admin_id = None
        self.user_emails = set()
        self.user_ids = set()
        self.notification_recipients = set()
        self.customer_emails = set()
        self.otp_ids = set()
        self.notification_ids = set()
        self.session_ids = set()
        self.audit_ids = set()
        self.customer_ids = set()
        self.orders = []
        self.order_ids = set()
        self.order_numbers = set()
        self.order_line_ids = set()
        self.payment_ids = set()
        self.po_ids = set()
        self.po_numbers = set()
        self.shipment_ids = set()
        self.ledger_ids = set()
        self.supplier_ids = set()
        self.supplier_rate_ids = set()

    def track_user(self, email, uid=None):
        if email:
            email = str(email)
            self.user_emails.add(email)
            self.notification_recipients.add(email)
        if uid is not None:
            self.user_ids.add(str(uid))
        return email

    def track_recipient(self, email):
        if email:
            email = str(email)
            self.customer_emails.add(email)
            self.notification_recipients.add(email)
        return email

    def track_product(self, product):
        self.product = dict(product)
        return self.product

    def track_customer(self, cid):
        if cid is not None:
            self.customer_ids.add(str(cid))
        return cid

    def track_order(self, oid, number=None):
        if oid is not None:
            self.order_ids.add(str(oid))
        if number:
            self.order_numbers.add(str(number))
        return oid

    def track_line(self, lid):
        if lid is not None:
            self.order_line_ids.add(str(lid))
        return lid

    def track_payment(self, pid):
        if pid is not None:
            self.payment_ids.add(str(pid))
        return pid

    def track_po(self, pid=None, number=None):
        if pid is not None:
            self.po_ids.add(str(pid))
        if number:
            self.po_numbers.add(str(number))
        return pid

    def track_shipment(self, sid):
        if sid is not None:
            self.shipment_ids.add(str(sid))
        return sid

    def track_ledger(self, lid):
        if lid is not None:
            self.ledger_ids.add(str(lid))
        return lid

    def track_supplier(self, sid):
        if sid is not None:
            self.supplier_ids.add(str(sid))
        return sid

    def track_rate(self, rid):
        if rid is not None:
            self.supplier_rate_ids.add(str(rid))
        return rid

    def track_otp(self, oid):
        if oid is not None:
            self.otp_ids.add(str(oid))
        return oid

    def track_notification(self, nid):
        if nid is not None:
            self.notification_ids.add(str(nid))
        return nid

    def track_session(self, sid):
        if sid is not None:
            self.session_ids.add(str(sid))
        return sid

    def track_audit(self, aid):
        if aid is not None:
            self.audit_ids.add(str(aid))
        return aid


def _rows(q: str, **p):
    """Read-only helper for exact-ID capture. No implicit commit."""
    with engine().connect() as c:
        return [dict(r) for r in c.execute(text(q), p).mappings().all()]


def _cleanup(fx: _Fx):
    # Cleanup runs in finally. Any exception here propagates; nothing is swallowed.
    with engine().begin() as c:
        def all_ids(q, **p):
            return [str(r["id"]) for r in c.execute(text(q), p).mappings().all()]

        def run(q, **p):
            c.execute(text(q), p)

        user_emails = sorted(fx.user_emails)
        user_ids = set(fx.user_ids)
        if user_emails:
            user_ids.update(all_ids(
                "select id::text as id from users where email = any(cast(:es as text[]))", es=user_emails))

        notification_recipients = sorted(fx.notification_recipients | fx.user_emails)
        order_numbers = sorted(fx.order_numbers)
        order_ids = set(fx.order_ids)
        if order_numbers:
            order_ids.update(all_ids(
                "select id::text as id from orders where number = any(cast(:ns as text[]))", ns=order_numbers))

        customer_ids = set(fx.customer_ids)
        customer_emails = sorted(fx.customer_emails)
        if customer_emails:
            customer_ids.update(all_ids(
                "select id::text as id from customers where email = any(cast(:es as text[]))", es=customer_emails))

        supplier_ids = set(fx.supplier_ids)
        po_ids = set(fx.po_ids)
        po_numbers = sorted(fx.po_numbers)
        if po_numbers:
            po_ids.update(all_ids(
                "select id::text as id from purchase_orders where number = any(cast(:ns as text[]))", ns=po_numbers))
        if order_ids:
            po_ids.update(all_ids(
                "select id::text as id from purchase_orders where order_id = any(cast(:ids as uuid[]))",
                ids=sorted(order_ids)))

        payment_ids = set(fx.payment_ids)
        shipment_ids = set(fx.shipment_ids)
        line_ids = set(fx.order_line_ids)
        ledger_ids = set(fx.ledger_ids)
        if order_ids:
            ids = sorted(order_ids)
            payment_ids.update(all_ids(
                "select id::text as id from payments where order_id = any(cast(:ids as uuid[]))", ids=ids))
            shipment_ids.update(all_ids(
                "select id::text as id from shipments where order_id = any(cast(:ids as uuid[]))", ids=ids))
            line_ids.update(all_ids(
                "select id::text as id from order_lines where order_id = any(cast(:ids as uuid[]))", ids=ids))
            ledger_ids.update(all_ids(
                "select id::text as id from commission_ledger where order_id = any(cast(:ids as uuid[]))", ids=ids))
        if fx.product and fx.product.get("id"):
            line_ids.update(all_ids(
                "select id::text as id from order_lines where product_id = :id", id=fx.product["id"]))

        rate_ids = set(fx.supplier_rate_ids)
        if supplier_ids:
            rate_ids.update(all_ids(
                "select id::text as id from supplier_rates where supplier_id = any(cast(:ids as uuid[]))",
                ids=sorted(supplier_ids)))

        otp_ids = set(fx.otp_ids)
        if user_emails:
            otp_ids.update(all_ids(
                "select id::text as id from otp_codes where identifier = any(cast(:es as text[]))", es=user_emails))

        session_ids = set(fx.session_ids)
        if user_ids:
            ids = sorted(user_ids)
            session_ids.update(all_ids(
                "select id::text as id from sessions where user_id = any(cast(:ids as uuid[]))", ids=ids))

        notification_ids = set(fx.notification_ids)
        if notification_recipients:
            notification_ids.update(all_ids(
                "select id::text as id from notifications where recipient = any(cast(:es as text[]))",
                es=notification_recipients))
        if order_numbers:
            notification_ids.update(all_ids(
                "select id::text as id from notifications "
                "where payload->>'order' = any(cast(:ns as text[])) or payload->>'orderNumber' = any(cast(:ns as text[]))",
                ns=order_numbers))

        audit_ids = set(fx.audit_ids)
        if user_ids:
            ids = sorted(user_ids)
            audit_ids.update(all_ids(
                "select id::text as id from audit_events where actor_id = any(cast(:ids as uuid[])) "
                "or (entity = 'user' and entity_id = any(cast(:tids as text[])))", ids=ids, tids=ids))
        if supplier_ids:
            audit_ids.update(all_ids(
                "select id::text as id from audit_events where entity = 'supplier' and entity_id = any(cast(:ids as text[]))",
                ids=sorted(supplier_ids)))
        if order_ids:
            audit_ids.update(all_ids(
                "select id::text as id from audit_events where entity = 'order' and entity_id = any(cast(:ids as text[]))",
                ids=sorted(order_ids)))
        if po_ids:
            audit_ids.update(all_ids(
                "select id::text as id from audit_events where entity = 'purchase_order' and entity_id = any(cast(:ids as text[]))",
                ids=sorted(po_ids)))

        # FK-safe deletion: dependent/outbox rows first, then parent records.
        if notification_ids:
            run("delete from notifications where id = any(cast(:ids as uuid[]))", ids=sorted(notification_ids))
        if audit_ids:
            run("delete from audit_events where id = any(cast(:ids as uuid[]))", ids=sorted(audit_ids))
        if session_ids:
            run("delete from sessions where id = any(cast(:ids as uuid[]))", ids=sorted(session_ids))
        if otp_ids:
            run("delete from otp_codes where id = any(cast(:ids as uuid[]))", ids=sorted(otp_ids))
        if ledger_ids:
            run("delete from commission_ledger where id = any(cast(:ids as uuid[]))", ids=sorted(ledger_ids))
        if shipment_ids:
            run("delete from shipments where id = any(cast(:ids as uuid[]))", ids=sorted(shipment_ids))
        if payment_ids:
            run("delete from payments where id = any(cast(:ids as uuid[]))", ids=sorted(payment_ids))
        if po_ids:
            run("delete from purchase_orders where id = any(cast(:ids as uuid[]))", ids=sorted(po_ids))
        if line_ids:
            run("delete from order_lines where id = any(cast(:ids as uuid[]))", ids=sorted(line_ids))
        if order_ids:
            run("delete from orders where id = any(cast(:ids as uuid[]))", ids=sorted(order_ids))
        if customer_ids:
            run("delete from customers where id = any(cast(:ids as uuid[]))", ids=sorted(customer_ids))
        if rate_ids:
            run("delete from supplier_rates where id = any(cast(:ids as uuid[]))", ids=sorted(rate_ids))
        if supplier_ids:
            run("delete from suppliers where id = any(cast(:ids as uuid[]))", ids=sorted(supplier_ids))
        if user_ids:
            run("delete from users where id = any(cast(:ids as uuid[]))", ids=sorted(user_ids))
        if fx.product and fx.product.get("id") and fx.product.get("sku"):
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
    email = _user(fx, "hsp_admin")
    fx.admin_email = email
    client = login(email)
    _capture_identity(fx, email)
    fx.admin_id = next(iter(fx.user_ids), None)
    return client


@pytest.fixture
def anon():
    return TestClient(app)


def _user(fx: _Fx, role: str) -> str:
    email = fx.track_user(make_user(role))
    rows = _rows("select id::text as id from users where email = :e", e=email)
    if rows:
        fx.track_user(email, rows[0]["id"])
    return email


def _capture_identity(fx: _Fx, email: str):
    rows = _rows("select id::text as id from users where email = :e", e=email)
    for r in rows:
        fx.track_user(email, r["id"])
    for r in _rows("select id::text as id from otp_codes where identifier = :e", e=email):
        fx.track_otp(r["id"])
    for r in _rows("select id::text as id from notifications where recipient = :e", e=email):
        fx.track_notification(r["id"])
    if fx.user_ids:
        ids = sorted(fx.user_ids)
        for r in _rows("select id::text as id from sessions where user_id = any(cast(:ids as uuid[]))", ids=ids):
            fx.track_session(r["id"])
        for r in _rows(
            "select id::text as id from audit_events where actor_id = any(cast(:ids as uuid[])) "
            "or (entity = 'user' and entity_id = any(cast(:tids as text[])))", ids=ids, tids=ids
        ):
            fx.track_audit(r["id"])


def _create_product(fx: _Fx):
    token = uuid.uuid4().hex[:10]
    product = {
        "id": f"admin-api-product-{token}",
        "sku": f"ADMINAPI-{token.upper()}",
        "slug": f"admin-api-product-{token}",
        "name": f"Admin API Product {token}",
        "division": "corporate",
    }
    sql(
        """insert into products (id, sku, slug, name, division, budget_band, category_slug,
                                 price_paise, cost_paise, gst_rate_bps, active)
           values (:id, :sku, :slug, :name, 'corporate', 'under_500', 'stationery',
                   42000, 26000, 1800, true)""",
        id=product["id"], sku=product["sku"], slug=product["slug"], name=product["name"],
    )
    return fx.track_product(product)


def _order_id(fx: _Fx, number: str):
    for rec in fx.orders:
        if rec["number"] == number:
            return rec["id"]
    rows = _rows("select id::text as id from orders where number = :n", n=number)
    if rows:
        fx.track_order(rows[0]["id"], number)
        return rows[0]["id"]
    return None


def _capture_order(fx: _Fx, number: str):
    oid = _order_id(fx, number)
    if not oid:
        return
    fx.track_order(oid, number)
    for r in _rows("select id::text as id from order_lines where order_id = cast(:o as uuid)", o=oid):
        fx.track_line(r["id"])
    for r in _rows("select id::text as id from payments where order_id = cast(:o as uuid)", o=oid):
        fx.track_payment(r["id"])
    for r in _rows("select id::text as id from purchase_orders where order_id = cast(:o as uuid)", o=oid):
        fx.track_po(r["id"])
    for r in _rows("select id::text as id from shipments where order_id = cast(:o as uuid)", o=oid):
        fx.track_shipment(r["id"])
    for r in _rows("select id::text as id from commission_ledger where order_id = cast(:o as uuid)", o=oid):
        fx.track_ledger(r["id"])
    for r in _rows(
        "select id::text as id from notifications where payload->>'order' = :n or payload->>'orderNumber' = :n", n=number
    ):
        fx.track_notification(r["id"])
    for r in _rows("select id::text as id from audit_events where entity = 'order' and entity_id = :n", n=oid):
        fx.track_audit(r["id"])
    po_ids = sorted(fx.po_ids)
    if po_ids:
        for r in _rows(
            "select id::text as id from audit_events where entity = 'purchase_order' and entity_id = any(cast(:ids as text[]))",
            ids=po_ids,
        ):
            fx.track_audit(r["id"])


def _capture_po(fx: _Fx, po_number: str):
    fx.track_po(None, po_number)
    for r in _rows("select id::text as id from purchase_orders where number = :n", n=po_number):
        fx.track_po(r["id"], po_number)


def _capture_supplier(fx: _Fx, supplier_id: str):
    fx.track_supplier(supplier_id)
    for r in _rows("select id::text as id from supplier_rates where supplier_id = cast(:s as uuid)", s=supplier_id):
        fx.track_rate(r["id"])
    for r in _rows(
        "select id::text as id from audit_events where entity = 'supplier' and entity_id = :s", s=str(supplier_id)
    ):
        fx.track_audit(r["id"])


def _order(fx: _Fx, paid: int = 0, total: int = 49560) -> str:
    product = fx.product or _create_product(fx)
    number = f"O-PY-{uuid.uuid4().hex[:8].upper()}"
    email = fx.track_recipient(f"buyer-{uuid.uuid4().hex[:8]}@hsp.test")
    c = sql(
        """insert into customers (kind, name, email, dedupe_key) values ('individual', 'Py Buyer', :e, :e)
           returning id::text as id""",
        e=email,
    )
    fx.track_customer(c["id"])
    o = sql(
        """insert into orders (number, customer_id, status, subtotal_paise, gst_paise, total_paise, paid_paise)
           values (:n, cast(:c as uuid), 'confirmed', 42000, 7560, :t, :p) returning id::text as id""",
        n=number, c=c["id"], t=total, p=paid,
    )
    fx.track_order(o["id"], number)
    line = sql(
        """insert into order_lines (order_id, product_id, quantity, unit_price_paise, gst_rate_bps)
           values (cast(:o as uuid), :p, 1, 42000, 1800) returning id::text as id""",
        o=o["id"], p=product["id"],
    )
    fx.track_line(line["id"])
    fx.orders.append({
        "id": str(o["id"]),
        "number": number,
        "customer_id": str(c["id"]),
        "line_id": str(line["id"]),
    })
    return number


def test_health(anon):
    assert anon.get("/api/health").json() == {"ok": True}


def test_admin_requires_sign_in_and_staff_role(anon, fx):
    assert anon.get("/api/admin/dashboard").status_code == 401
    email = _user(fx, "customer")
    customer = login(email)
    _capture_identity(fx, email)
    assert customer.get("/api/admin/dashboard").status_code == 403


def test_bad_otp_is_rejected_and_counted(anon, fx):
    email = _user(fx, "customer")
    issued = anon.post("/api/auth/otp", json={"identifier": email})
    assert issued.status_code == 200
    dev_code = issued.json().get("devCode")
    bad_code = "000000" if dev_code != "000000" else "999999"
    _capture_identity(fx, email)
    r = anon.post("/api/auth/verify", json={"identifier": email, "code": bad_code})
    assert r.status_code == 400
    _capture_identity(fx, email)
    row = sql("select attempts, consumed_at from otp_codes where identifier = :e order by created_at desc limit 1", e=email)
    assert row["attempts"] == 1 or row["consumed_at"] is not None


def test_me_and_logout(admin, fx):
    me = admin.get("/api/auth/me").json()
    assert me["role"] == "hsp_admin"
    admin.post("/api/auth/logout")
    _capture_identity(fx, fx.admin_email)
    assert admin.get("/api/auth/me").status_code == 401


def test_dashboard(admin, fx):
    product = fx.product or _create_product(fx)
    s = admin.post("/api/admin/suppliers", json={"name": f"Py Dashboard {uuid.uuid4().hex[:6]}", "city": "Pune"}).json()
    _capture_supplier(fx, s["id"])
    d = admin.get("/api/admin/dashboard").json()
    assert any(x["division"] == product["division"] and x["n"] >= 1 for x in d["divisions"])
    assert any(x["role"] == "hsp_admin" and x["n"] >= 1 for x in d["roles"])
    assert any(
        e.get("action") == "supplier.create" and e.get("entity") == "supplier" and e.get("entityId") == s["id"]
        for e in d["events"]
    )


def test_supplier_lifecycle(admin, fx):
    product = fx.product or _create_product(fx)
    name = f"Py Supplier {uuid.uuid4().hex[:6]}"
    s = admin.post("/api/admin/suppliers", json={"name": name, "city": "Pune"}).json()
    _capture_supplier(fx, s["id"])
    assert s["status"] == "pending"
    assert admin.post(f"/api/admin/suppliers/{s['id']}/status", json={"status": "approved"}).status_code == 200
    _capture_supplier(fx, s["id"])
    bad_sku = f"NOPE-{uuid.uuid4().hex[:8].upper()}"
    r = admin.post(f"/api/admin/suppliers/{s['id']}/rates", json={"sku": bad_sku, "costPaise": 100})
    assert r.status_code == 400 and "Unknown SKU" in r.json()["detail"]
    assert admin.post(
        f"/api/admin/suppliers/{s['id']}/rates", json={"sku": product["sku"], "costPaise": 25000}
    ).status_code == 200
    _capture_supplier(fx, s["id"])
    listed = next(x for x in admin.get("/api/admin/suppliers").json() if x["id"] == s["id"])
    assert listed["status"] == "approved" and listed["rates"][0]["sku"] == product["sku"]
    events = sql("select count(*)::int as n from audit_events where entity = 'supplier' and entity_id = :id", id=s["id"])
    assert events["n"] == 3


def test_order_guards_and_full_fulfilment(admin, fx):
    total = 49560
    number = _order(fx, paid=0, total=total)
    oid = _order_id(fx, number)
    r = admin.post(f"/api/admin/orders/{number}/steps", data={"step": "production"})
    assert r.status_code == 400 and "advance" in r.json()["detail"]

    sql("update orders set paid_paise = total_paise where id = cast(:o as uuid)", o=oid)
    provider_order_id = f"order_py_{number}"
    payment = sql(
        """insert into payments (order_id, provider_order_id, amount_paise, status)
           values (cast(:o as uuid), :p, :a, 'captured') returning id::text as id""",
        o=oid, p=provider_order_id, a=total,
    )
    fx.track_payment(payment["id"])
    assert admin.post(f"/api/admin/orders/{number}/steps", data={"step": "production"}).status_code == 200
    _capture_order(fx, number)

    s = admin.post("/api/admin/suppliers", json={"name": f"Py PO {uuid.uuid4().hex[:6]}"}).json()
    _capture_supplier(fx, s["id"])
    r = admin.post(f"/api/admin/orders/{number}/steps", data={"step": "po", "supplierId": s["id"]})
    assert r.status_code == 400 and "approved suppliers" in r.json()["detail"]
    admin.post(f"/api/admin/suppliers/{s['id']}/status", json={"status": "approved"})
    _capture_supplier(fx, s["id"])
    admin.post(
        f"/api/admin/suppliers/{s['id']}/rates", json={"sku": fx.product["sku"], "costPaise": 26000}
    )
    _capture_supplier(fx, s["id"])
    r = admin.post(f"/api/admin/orders/{number}/steps", data={"step": "po", "supplierId": s["id"]})
    assert r.status_code == 200 and r.json()["result"]["number"].startswith("PO-")
    _capture_po(fx, r.json()["result"]["number"])
    _capture_order(fx, number)

    assert admin.post(f"/api/admin/orders/{number}/steps", data={"step": "dispatch", "courier": "Delhivery"}).status_code == 400
    assert admin.post(
        f"/api/admin/orders/{number}/steps",
        data={"step": "dispatch", "courier": "Delhivery", "tracking": "DL1"},
    ).status_code == 200
    _capture_order(fx, number)
    assert admin.post(f"/api/admin/orders/{number}/steps", data={"step": "cancel"}).status_code == 400
    assert admin.post(
        f"/api/admin/orders/{number}/steps", data={"step": "deliver", "proof": "signed POD"}
    ).status_code == 200
    _capture_order(fx, number)
    assert admin.post(f"/api/admin/orders/{number}/steps", data={"step": "close"}).status_code == 200
    _capture_order(fx, number)

    d = admin.get(f"/api/admin/orders/{number}").json()
    assert d["order"]["status"] == "closed" and d["order"]["balancePaise"] == 0
    assert d["shipments"][0]["trackingNumber"] == "DL1"
    assert [a["action"] for a in d["audit"]] == [
        "order.production_approved", "order.dispatch", "order.deliver", "order.close"]


def test_finance_cannot_run_order_steps(fx):
    email = _user(fx, "hsp_finance")
    finance = login(email)
    _capture_identity(fx, email)
    number = _order(fx)
    r = finance.post(f"/api/admin/orders/{number}/steps", data={"step": "cancel"})
    assert r.status_code == 403
    _capture_order(fx, number)


def test_cancel_unpaid_order(admin, fx):
    number = _order(fx)
    assert admin.post(f"/api/admin/orders/{number}/steps", data={"step": "cancel"}).status_code == 200
    _capture_order(fx, number)
    assert admin.get(f"/api/admin/orders/{number}").json()["order"]["status"] == "cancelled"


def test_session_cookie_is_shared_with_nextjs_format(admin):
    import jwt
    from app.config import settings

    payload = jwt.decode(admin.cookies["hsp_session"], settings().session_secret, algorithms=["HS256"])
    assert set(payload) >= {"sid", "uid", "role", "exp"}
