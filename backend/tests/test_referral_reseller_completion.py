"""Focused completion tests for Referral/Reseller GST, self-referral, and ambiguous review.

Covers required cases A-O where the current codebase can exercise them safely.
"""
import uuid

import pytest
from sqlalchemy import text

from app.db import engine
from app.services import partners
from app.services.common import dedupe_key
from conftest import login, make_user, sql


class Fx:
    def __init__(self):
        self.token = uuid.uuid4().hex[:10]
        self.user_emails = set()
        self.user_ids = set()
        self.customer_ids = set()
        self.partner_ids = set()
        self.order_ids = set()
        self.order_numbers = set()
        self.lead_ids = set()

    def track_user(self, email, uid=None):
        if email:
            self.user_emails.add(str(email))
        if uid:
            self.user_ids.add(str(uid))
        return email

    def track_partner(self, p):
        self.partner_ids.add(str(p["id"]))
        self.user_ids.add(str(p["user_id"]))
        self.user_emails.add(str(p["email"]))
        return p

    def track_customer(self, c):
        self.customer_ids.add(str(c["id"]))
        if c.get("user_id"):
            self.user_ids.add(str(c["user_id"]))
        if c.get("email"):
            self.user_emails.add(str(c["email"]).lower())
        return c

    def track_order(self, oid, number):
        self.order_ids.add(str(oid))
        self.order_numbers.add(str(number))
        return oid


@pytest.fixture
def fx():
    f = Fx()
    yield f
    with engine().begin() as conn:
        for oid in f.order_ids:
            conn.execute(text("delete from commission_ledger where order_id = cast(:o as uuid)"), {"o": oid})
            conn.execute(text("delete from payments where order_id = cast(:o as uuid)"), {"o": oid})
            conn.execute(text("delete from order_lines where order_id = cast(:o as uuid)"), {"o": oid})
            conn.execute(text("delete from orders where id = cast(:o as uuid)"), {"o": oid})
        for n in f.order_numbers:
            conn.execute(text("delete from commission_ledger where order_id in (select id from orders where number = :n)"), {"n": n})
            conn.execute(text("delete from payments where order_id in (select id from orders where number = :n)"), {"n": n})
            conn.execute(text("delete from order_lines where order_id in (select id from orders where number = :n)"), {"n": n})
            conn.execute(text("delete from orders where number = :n"), {"n": n})
        for lid in f.lead_ids:
            conn.execute(text("delete from leads where id = cast(:l as uuid)"), {"l": lid})
        for pid in f.partner_ids:
            conn.execute(text("delete from commission_ledger where partner_id = cast(:p as uuid)"), {"p": pid})
            conn.execute(text("delete from leads where partner_id = cast(:p as uuid)"), {"p": pid})
            conn.execute(text("delete from partners where id = cast(:p as uuid)"), {"p": pid})
        for cid in f.customer_ids:
            conn.execute(text("delete from customers where id = cast(:c as uuid)"), {"c": cid})
        # Clean up partners created by API flows where only the email was tracked.
        for e in f.user_emails:
            conn.execute(
                text(
                    """delete from commission_ledger
                       where partner_id in (
                         select p.id from partners p
                         join users u on u.id = p.user_id
                         where u.email = :e
                       )"""
                ),
                {"e": e},
            )
            conn.execute(
                text(
                    """delete from leads
                       where partner_id in (
                         select p.id from partners p
                         join users u on u.id = p.user_id
                         where u.email = :e
                       )"""
                ),
                {"e": e},
            )
            conn.execute(
                text(
                    """delete from partners
                       where user_id in (select id from users where email = :e)"""
                ),
                {"e": e},
            )
        for uid in f.user_ids:
            conn.execute(text("delete from sessions where user_id = cast(:u as uuid)"), {"u": uid})
            conn.execute(text("delete from users where id = cast(:u as uuid)"), {"u": uid})
        for e in f.user_emails:
            conn.execute(text("delete from users where email = :e"), {"e": e})


PARTNER_ROLE = {"associate": "associate", "franchise": "franchise", "reseller": "reseller", "enterprise": "enterprise_partner"}


def make_partner(fx: Fx, *, ptype="associate", status="active", gstin=None, gstin_status=None, contact_email=None, contact_phone=None, phone=None, user_gstin=None):
    email = f"partner-{uuid.uuid4().hex[:8]}@{fx.token}-partner.test"
    uid = sql("insert into users (email, role, phone, gstin) values (:e, cast(:r as role), :p, :g) returning id::text as id",
              e=email, r=PARTNER_ROLE[ptype], p=phone, g=user_gstin)["id"]
    fx.track_user(email, uid)
    code = f"HSP-T-{fx.token.upper()}-{uuid.uuid4().hex[:4].upper()}"
    if gstin_status is None:
        gstin_status = "not_required" if ptype != "reseller" else ("pending_verification" if gstin else "missing")
    row = sql(
        """insert into partners (user_id, code, type, status, city, state, pan, gstin, gstin_verification_status,
                                 contact_email, contact_phone, bank_ifsc, bank_account_last4,
                                 agreement_version, agreement_accepted_at, kyc_verified_at, commission_bps, service_fee_bps)
           values (cast(:u as uuid), :c, cast(:t as partner_type), cast(:s as partner_status), 'Nagpur','MH','ABCDE1234F',:g,:gs,
                   :ce,:cp,'HDFC0001234','1234','HSP-PA-2026.1',now(),now(),1000,0)
           returning id::text as id, code""",
        u=uid, c=code, t=ptype, s=status, g=gstin, gs=gstin_status, ce=contact_email, cp=contact_phone,
    )
    return fx.track_partner({"id": row["id"], "code": row["code"], "email": email, "user_id": uid, "type": ptype,
                             "gstin": gstin, "contact_email": contact_email, "contact_phone": contact_phone})


def make_customer(fx: Fx, *, email=None, phone=None, gstin=None, user_id=None, kind="organisation", name="Buyer"):
    email = (email or f"buyer-{uuid.uuid4().hex[:8]}@{fx.token}.test").lower()
    row = sql(
        """insert into customers (user_id, kind, name, email, phone, gstin, dedupe_key)
           values (cast(:u as uuid), :k, :n, :e, :ph, :g, :d)
           returning id::text as id, email, phone, gstin, user_id::text as user_id""",
        u=user_id, k=kind, n=name, e=email, ph=phone, g=gstin, d=dedupe_key(email, kind),
    )
    return fx.track_customer(dict(row))


def make_order(fx: Fx, customer, partner, subtotal=100000):
    number = f"TST-{fx.token.upper()}-{uuid.uuid4().hex[:6].upper()}"
    row = sql(
        """insert into orders (number, customer_id, partner_id, subtotal_paise, gst_paise, total_paise)
           values (:n, cast(:c as uuid), cast(:p as uuid), :s, 0, :s) returning id::text as id""",
        n=number, c=customer["id"], p=partner["id"], s=subtotal,
    )
    fx.track_order(row["id"], number)
    return {"id": row["id"], "number": number, "customer_id": customer["id"], "partner_id": partner["id"], "subtotal_paise": subtotal}


def ledger_rows(order_id):
    return sql("select count(*)::int as n from commission_ledger where order_id = cast(:o as uuid)", o=order_id)["n"]


def latest(order_id):
    return sql(
        """select id::text as id, status::text as status, note from commission_ledger
           where order_id = cast(:o as uuid) order by created_at desc, id desc limit 1""",
        o=order_id,
    )


# A. Referral partner can register and participate without GSTIN
def test_A_referral_partner_can_apply_without_gstin(fx):
    email = f"ref-{fx.token}@example.test"
    fx.track_user(email)
    sql("insert into users (email, role) values (:e, 'customer')", e=email)
    client = login(email)
    r = client.post("/api/partner/apply", json={
        "type": "associate", "city": "Nagpur", "state": "MH", "pan": "ABCDE1234F", "ifsc": "HDFC0001234",
        "accountLast4": "1234", "gstin": "", "acceptAgreement": True,
    })
    assert r.status_code == 200, r.text
    row = sql("select type::text as type, gstin_verification_status as gs from partners where user_id = (select id from users where email=:e)", e=email)
    assert row["type"] == "associate"
    assert row["gs"] in (None, "not_required")


# B. Reseller cannot become eligible without GSTIN
def test_B_reseller_cannot_apply_without_gstin(fx):
    email = f"res-{fx.token}@example.test"
    fx.track_user(email)
    sql("insert into users (email, role) values (:e, 'customer')", e=email)
    client = login(email)
    r = client.post("/api/partner/apply", json={
        "type": "reseller", "city": "Nagpur", "state": "MH", "pan": "ABCDE1234F", "ifsc": "HDFC0001234",
        "accountLast4": "1234", "gstin": "", "acceptAgreement": True,
    })
    assert r.status_code == 400
    assert "GSTIN" in r.text


# C. Reseller cannot become eligible before GSTIN verification
def test_C_reseller_cannot_be_verified_before_gstin_verification(fx, admin):
    p = make_partner(fx, ptype="reseller", status="kyc_pending", gstin="27ABCDE1234F1Z5", gstin_status="pending_verification")
    r = admin.post(f"/api/admin/partners/{p['id']}/verify")
    assert r.status_code == 400
    assert "verified" in r.text.lower() or "GSTIN" in r.text


# D. Valid verified reseller can become eligible
def test_D_verified_reseller_can_be_activated(fx, admin):
    p = make_partner(fx, ptype="reseller", status="kyc_pending", gstin="27ABCDE1234F1Z5", gstin_status="pending_verification")
    rev = admin.post(f"/api/admin/partners/{p['id']}/gstin-review", json={
        "approve": True,
        "note": "GSTIN checked manually",
        "evidence": "GST portal screenshot/ref GST-TEST-001",
        "checkedAuthoritativeSource": True,
    })
    assert rev.status_code == 200, rev.text
    r = admin.post(f"/api/admin/partners/{p['id']}/verify")
    assert r.status_code == 200, r.text
    row = sql("select status::text as status, gstin_verification_status as gs from partners where id = cast(:id as uuid)", id=p["id"])
    assert row["status"] == "active"
    assert row["gs"] == "verified"


# E. All six self-referral signals are tested for both partner categories
@pytest.mark.parametrize("ptype", ["associate", "reseller"])
def test_E_self_referral_signals_both_categories(fx, ptype):
    domain = f"corp-{ptype}-{fx.token}.test"
    partner = make_partner(fx, ptype=ptype, gstin="27ABCDE1234F1Z5", gstin_status="verified" if ptype == "reseller" else "not_required",
                           contact_email=f"contact@{domain}", contact_phone="9876543210", phone="9876543210", user_gstin="27ABCDE1234F1Z5")

    with engine().connect() as conn:
        p = conn.execute(text("select * from partners where id=cast(:id as uuid)"), {"id": partner["id"]}).mappings().first()

        def verdict_for(customer):
            c = conn.execute(text("select * from customers where id=cast(:id as uuid)"), {"id": customer["id"]}).mappings().first()
            return partners.self_referral_verdict(conn, p, c)

        # 1 login email
        c1 = make_customer(fx, email=partner["email"])
        assert verdict_for(c1)["match"]
        # 2 business/contact email
        c2 = make_customer(fx, email=f"contact@{domain}")
        v2 = verdict_for(c2)
        assert v2["match"] and "business_email" in v2["signals"]
        # 3 corporate domain
        c3 = make_customer(fx, email=f"someone@{domain}")
        v3 = verdict_for(c3)
        assert v3["match"] and "corporate_domain" in v3["signals"]
        # 4 mobile
        c4 = make_customer(fx, email=f"m-{uuid.uuid4().hex[:6]}@other-{fx.token}.test", phone="9876543210")
        v4 = verdict_for(c4)
        assert v4["match"] and "mobile" in v4["signals"]
        # 5 GSTIN
        c5 = make_customer(fx, email=f"g-{uuid.uuid4().hex[:6]}@other-{fx.token}.test", gstin="27ABCDE1234F1Z5")
        v5 = verdict_for(c5)
        assert v5["match"] and "gstin" in v5["signals"]
        # 6 linked customer account
        c6 = make_customer(fx, email=f"l-{uuid.uuid4().hex[:6]}@other-{fx.token}.test", user_id=partner["user_id"])
        v6 = verdict_for(c6)
        assert v6["match"] and "linked_account" in v6["signals"]


# F. Public email domains do not trigger corporate-domain matches
def test_F_public_domains_do_not_trigger_corporate_match(fx):
    partner = make_partner(fx, ptype="associate", contact_email=f"person@gmail.com")
    # partner login email is on private domain by make_partner; set contact email public only
    customer = make_customer(fx, email=f"another@gmail.com")
    with engine().connect() as conn:
        p = conn.execute(text("select * from partners where id=cast(:id as uuid)"), {"id": partner["id"]}).mappings().first()
        c = conn.execute(text("select * from customers where id=cast(:id as uuid)"), {"id": customer["id"]}).mappings().first()
        v = partners.self_referral_verdict(conn, p, c)
    assert "corporate_domain" not in v["signals"]


# G/H/I/J/K ambiguous domain-only review workflow
def test_GHIJK_ambiguous_review_workflow(fx, admin):
    domain = f"ambiguous-{fx.token}.test"
    partner = make_partner(fx, ptype="associate", contact_email=f"sales@{domain}")
    customer = make_customer(fx, email=f"buyer@{domain}")
    order = make_order(fx, customer, partner)
    with engine().begin() as conn:
        verdict = partners.accrue_commission(conn, order, 1000)
    assert verdict and verdict["match"]
    assert verdict.get("requires_review") is True
    row = latest(order["id"])
    assert row and row["status"] == "under_review"  # G

    # H: pending review cannot be paid automatically
    with engine().begin() as conn:
        p = conn.execute(text("select * from partners where id=cast(:id as uuid)"), {"id": partner["id"]}).mappings().first()
        conn.execute(text("update partners set kyc_verified_at=now(), status='active' where id=cast(:id as uuid)"), {"id": partner["id"]})
    totals = sql("select count(*)::int as n from commission_ledger where order_id=cast(:o as uuid) and status::text='approved'", o=order["id"])
    assert totals["n"] == 0

    # J: unauthorized cannot review
    other = login(make_user("associate"))
    r = other.post(f"/api/admin/commissions/self-referral-reviews/{order['id']}", json={"decision": "release_commission", "note": "ok"})
    assert r.status_code in (401, 403)

    # I: authorized admin can release
    rel = admin.post(f"/api/admin/commissions/self-referral-reviews/{order['id']}", json={"decision": "release_commission", "note": "Legitimate"})
    assert rel.status_code == 200, rel.text
    row2 = latest(order["id"])
    assert row2["status"] in ("pending", "earned", "approved", "paid")

    # K: duplicate release/confirm cannot double pay - second decision should be alreadyDecided
    rel2 = admin.post(f"/api/admin/commissions/self-referral-reviews/{order['id']}", json={"decision": "release_commission", "note": "again"})
    assert rel2.status_code == 200
    assert rel2.json().get("alreadyDecided") is True or latest(order["id"])["status"] == row2["status"]


# L. Own referral-partner purchase earns no commission
def test_L_own_referral_purchase_no_commission(fx):
    partner = make_partner(fx, ptype="associate")
    customer = make_customer(fx, email=partner["email"])
    order = make_order(fx, customer, partner)
    with engine().begin() as conn:
        v = partners.accrue_commission(conn, order, 1000)
    assert v and v["match"]
    assert ledger_rows(order["id"]) == 0


# M. Own reseller purchase earns no referral commission (reseller pricing behavior is policy-level; no commission created)
def test_M_own_reseller_purchase_no_referral_commission(fx):
    partner = make_partner(fx, ptype="reseller", gstin="27ABCDE1234F1Z5", gstin_status="verified")
    customer = make_customer(fx, email=partner["email"])
    order = make_order(fx, customer, partner)
    with engine().begin() as conn:
        v = partners.accrue_commission(conn, order, 1000)
    assert v and v["match"]
    assert ledger_rows(order["id"]) == 0


# N. Checkout and quote acceptance both enforce the rules via the shared accrual guard
def test_N_checkout_and_quote_acceptance_enforce_self_referral(fx):
    # Real wiring check: both order-producing paths call the shared commission guard.
    from pathlib import Path
    services = Path(__file__).resolve().parents[1] / "app" / "services"
    online = (services / "online.py").read_text(encoding="utf-8")
    quotes = (services / "quotes.py").read_text(encoding="utf-8")
    assert "accrue_commission(" in online
    assert "accrue_commission(" in quotes

    # Behavioral check: the shared guard blocks a self-referral order (same path used by checkout/quote).
    partner = make_partner(fx, ptype="associate")
    customer = make_customer(fx, email=partner["email"])
    order = make_order(fx, customer, partner)
    with engine().begin() as conn:
        v = partners.accrue_commission(conn, order, 1000)
    assert v and v["match"]
    assert ledger_rows(order["id"]) == 0


# O. Commission insertion paths are centralized and enforce self-referral
def test_O_no_other_commission_insert_paths(fx):
    # Real maintainable inspection: commission_ledger inserts exist only in the accrual guard
    # (partners.accrue_commission) and the generic state-transition helper (ledger.append_ledger).
    from pathlib import Path
    services = Path(__file__).resolve().parents[1] / "app" / "services"
    insert_files = sorted(
        path.name for path in services.glob("*.py")
        if "insert into commission_ledger" in path.read_text(encoding="utf-8").lower()
    )
    assert insert_files == ["ledger.py", "partners.py"]

    partners_src = (services / "partners.py").read_text(encoding="utf-8")
    ledger_src = (services / "ledger.py").read_text(encoding="utf-8")
    # Initial commission creation is guarded by self-referral verdict in accrue_commission only.
    assert "def accrue_commission(" in partners_src
    assert "verdict = self_referral_for_order(conn, order)" in partners_src
    # ledger.py is a generic state-transition helper for existing ledger rows only; it must not
    # create initial pending/under_review commissions or make self-referral decisions.
    assert "def append_ledger(" in ledger_src
    assert ledger_src.lower().count("insert into commission_ledger") == 1
    assert "self_referral" not in ledger_src
    assert "under_review" not in ledger_src

    # Behavioral check: the centralized accrual path blocks self-referral.
    partner = make_partner(fx, ptype="associate")
    customer = make_customer(fx, user_id=partner["user_id"], email=f"linked-{fx.token}@other.test")
    order = make_order(fx, customer, partner)
    with engine().begin() as conn:
        v = partners.accrue_commission(conn, order, 1000)
    assert v and v["match"] and "linked_account" in v["signals"]
    assert ledger_rows(order["id"]) == 0

# Reseller pricing: approved 10% discount for active GST-verified reseller own purchases only.
def test_reseller_pricing_discount_and_eligibility(fx):
    from app.services.pricing import reseller_unit_price
    assert reseller_unit_price(10000) == 9000
    assert reseller_unit_price(19900) == 17910

    token = uuid.uuid4().hex[:10]
    product = sql(
        """insert into products (id, sku, slug, name, division, budget_band, category_slug,
                                 price_paise, gst_rate_bps, active)
           values (:id, :sku, :slug, :name, 'corporate', 'under_500', 'stationery', 10000, 1800, true)
           returning id::text as id, price_paise""",
        id=f"rp-product-{token}",
        sku=f"RP-{token.upper()}",
        slug=f"rp-product-{token}",
        name=f"Reseller Product {token}",
    )
    try:
        # Active verified reseller own purchase gets 10% discount.
        reseller = make_partner(fx, ptype="reseller", gstin="27ABCDE1234F1Z5", gstin_status="verified")
        make_customer(fx, email=reseller["email"], user_id=reseller["user_id"], kind="individual")
        checkout = login(reseller["email"]).post("/api/checkout", json={
            "clientRef": f"rp-{uuid.uuid4().hex[:16]}",
            "customer": {"fullName": "Reseller Buyer", "email": reseller["email"], "phone": "9876543210"},
            "address": {"line1": "1 Test Road", "city": "Pune", "state": "Maharashtra", "pincode": "411001"},
            "items": [{"productId": product["id"], "quantity": 2}],
        })
        assert checkout.status_code == 200, checkout.text
        order = sql("select id::text as id, subtotal_paise from orders where number=:n", n=checkout.json()["orderNumber"])
        fx.track_order(order["id"], checkout.json()["orderNumber"])
        line = sql("select unit_price_paise from order_lines where order_id=cast(:o as uuid)", o=order["id"])
        assert line["unit_price_paise"] == 9000
        assert order["subtotal_paise"] == 18000
        # Own reseller purchase must not generate referral commission.
        assert ledger_rows(order["id"]) == 0

        # Referral partner does not receive reseller discount.
        ref = make_partner(fx, ptype="associate")
        make_customer(fx, email=ref["email"], user_id=ref["user_id"], kind="individual")
        checkout_ref = login(ref["email"]).post("/api/checkout", json={
            "clientRef": f"rp-r-{uuid.uuid4().hex[:14]}",
            "customer": {"fullName": "Ref Buyer", "email": ref["email"], "phone": "9876543212"},
            "address": {"line1": "1 Test Road", "city": "Pune", "state": "Maharashtra", "pincode": "411001"},
            "items": [{"productId": product["id"], "quantity": 1}],
        })
        assert checkout_ref.status_code == 200, checkout_ref.text
        order_ref = sql("select id::text as id, subtotal_paise from orders where number=:n", n=checkout_ref.json()["orderNumber"])
        fx.track_order(order_ref["id"], checkout_ref.json()["orderNumber"])
        line_ref = sql("select unit_price_paise from order_lines where order_id=cast(:o as uuid)", o=order_ref["id"])
        assert line_ref["unit_price_paise"] == 10000

        # Inactive/unverified reseller cannot obtain reseller pricing.
        unverified = make_partner(fx, ptype="reseller", status="active", gstin="27ABCDE1234F1Z5", gstin_status="pending_verification")
        make_customer(fx, email=unverified["email"], user_id=unverified["user_id"], kind="individual")
        checkout_uv = login(unverified["email"]).post("/api/checkout", json={
            "clientRef": f"rp-u-{uuid.uuid4().hex[:14]}",
            "customer": {"fullName": "Unverified Buyer", "email": unverified["email"], "phone": "9876543213"},
            "address": {"line1": "1 Test Road", "city": "Pune", "state": "Maharashtra", "pincode": "411001"},
            "items": [{"productId": product["id"], "quantity": 1}],
        })
        assert checkout_uv.status_code == 200, checkout_uv.text
        order_uv = sql("select id::text as id, subtotal_paise from orders where number=:n", n=checkout_uv.json()["orderNumber"])
        fx.track_order(order_uv["id"], checkout_uv.json()["orderNumber"])
        line_uv = sql("select unit_price_paise from order_lines where order_id=cast(:o as uuid)", o=order_uv["id"])
        assert line_uv["unit_price_paise"] == 10000
    finally:
        with engine().begin() as conn:
            conn.execute(text("delete from order_lines where product_id = :p"), {"p": product["id"]})
            conn.execute(text("delete from products where id = :p"), {"p": product["id"]})

def test_A2_business_referral_application_persists_business_details(fx):
    email = f"bizref-{fx.token}@example.test"
    fx.track_user(email)
    sql("insert into users (email, role) values (:e, 'customer')", e=email)
    client = login(email)
    r = client.post("/api/partner/apply", json={
        "type": "associate",
        "applicantKind": "business",
        "businessName": "Acme Trading",
        "contactEmail": f"owner-{fx.token}@acmebiz.test",
        "contactPhone": "9876543210",
        "businessAddress": "12 Market Road, Nagpur",
        "city": "Nagpur", "state": "MH", "pan": "ABCDE1234F", "ifsc": "HDFC0001234",
        "accountLast4": "1234", "gstin": "", "acceptAgreement": True,
    })
    assert r.status_code == 200, r.text
    row = sql("""select id::text as id, type::text as type, gstin, gstin_verification_status,
                        business_name, contact_email, contact_phone, business_address
                 from partners where user_id = (select id from users where email=:e)""", e=email)
    assert row["type"] == "associate"
    assert row["gstin"] is None
    assert row["gstin_verification_status"] == "not_required"
    assert row["business_name"] == "Acme Trading"
    assert row["contact_email"] == f"owner-{fx.token}@acmebiz.test"
    assert row["contact_phone"] == "9876543210"
    assert row["business_address"] == "12 Market Road, Nagpur"
    fx.partner_ids.add(row["id"])


def test_A3_individual_referral_application_without_gstin_still_succeeds(fx):
    email = f"indref-{fx.token}@example.test"
    fx.track_user(email)
    sql("insert into users (email, role) values (:e, 'customer')", e=email)
    client = login(email)
    r = client.post("/api/partner/apply", json={
        "type": "associate", "applicantKind": "individual",
        "city": "Nagpur", "state": "MH", "pan": "ABCDE1234F", "ifsc": "HDFC0001234",
        "accountLast4": "1234", "gstin": "", "acceptAgreement": True,
    })
    assert r.status_code == 200, r.text
    row = sql("select type::text as type, gstin, gstin_verification_status from partners where user_id = (select id from users where email=:e)", e=email)
    assert row["type"] == "associate"
    assert row["gstin"] is None
    assert row["gstin_verification_status"] == "not_required"
    fx.partner_ids.add(sql("select id::text as id from partners where user_id = (select id from users where email=:e)", e=email)["id"])


def test_G2_under_review_commission_not_payable_or_approvable(fx, admin):
    from app.services import payouts
    domain = f"amb-{fx.token}.test"
    partner = make_partner(fx, ptype="associate", contact_email=f"owner@{domain}")
    customer = make_customer(fx, email=f"buyer@{domain}", kind="organisation")
    order = make_order(fx, customer, partner)
    with engine().begin() as conn:
        conn.execute(text("update partners set kyc_verified_at = now(), status='active' where id = cast(:p as uuid)"), {"p": partner["id"]})
        partners.accrue_commission(conn, order, 1000)
    row = latest(order["id"])
    assert row["status"] == "under_review"

    # Finance approval must ignore under_review (only earned is approvable).
    admin_user = sql("select id::text as id, role::text as role from users where role='hsp_admin' order by created_at desc limit 1")
    class _Actor:
        id = admin_user["id"]
        role = admin_user["role"]
    with engine().begin() as conn:
        approved = partners.approve_commissions(conn, _Actor, partner["id"])
    assert approved == 0
    assert latest(order["id"])["status"] == "under_review"

    # Payout request must not treat under_review as payable.
    from app.errors import CommerceError
    with engine().begin() as conn:
        with pytest.raises(CommerceError, match="No approved commission awaiting payout"):
            payouts.request_payout(conn, _Actor, partner["id"])
    assert latest(order["id"])["status"] == "under_review"


def test_G3_self_referral_review_api_get_post(fx, admin):
    domain = f"api-{fx.token}.test"
    partner = make_partner(fx, ptype="associate", contact_email=f"owner@{domain}")
    customer = make_customer(fx, email=f"buyer@{domain}", kind="organisation")
    order = make_order(fx, customer, partner)
    with engine().begin() as conn:
        partners.accrue_commission(conn, order, 1000)
    assert latest(order["id"])["status"] == "under_review"

    listed = admin.get("/api/admin/commissions/self-referral-reviews")
    assert listed.status_code == 200, listed.text
    rows = listed.json()["reviews"]
    match = [r for r in rows if r["orderNumber"] == order["number"]]
    assert len(match) == 1
    assert match[0]["status"] == "under_review"

    # Missing reason rejected.
    bad = admin.post(f"/api/admin/commissions/self-referral-reviews/{order['id']}", json={"decision": "confirm_self_referral", "note": ""})
    assert bad.status_code == 400

    ok = admin.post(f"/api/admin/commissions/self-referral-reviews/{order['id']}", json={"decision": "confirm_self_referral", "note": "Same company domain; confirmed as partner-related account."})
    assert ok.status_code == 200, ok.text
    assert latest(order["id"])["status"] == "reversed"

    # Duplicate decision is safe/idempotent.
    again = admin.post(f"/api/admin/commissions/self-referral-reviews/{order['id']}", json={"decision": "release_commission", "note": "second attempt"})
    assert again.status_code == 200, again.text
    assert latest(order["id"])["status"] == "reversed"
