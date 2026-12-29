"""Focused tests for Task A/B: reseller business details and reseller end-customer invoicing."""
import uuid

import pytest
from sqlalchemy import text

from app.db import engine
from conftest import login, make_user, sql


class Fx:
    def __init__(self):
        self.token = uuid.uuid4().hex[:10]
        self.user_emails = set()
        self.user_ids = set()
        self.partner_ids = set()
        self.invoice_ids = set()
        self.customer_ids = set()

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

    def cleanup(self):
        with engine().begin() as conn:
            for iid in list(self.invoice_ids):
                conn.execute(text("delete from reseller_invoice_items where invoice_id = cast(:id as uuid)"), {"id": iid})
                conn.execute(text("delete from reseller_invoices where id = cast(:id as uuid)"), {"id": iid})
            for pid in list(self.partner_ids):
                conn.execute(text("delete from commission_ledger where partner_id = cast(:id as uuid)"), {"id": pid})
                conn.execute(text("delete from leads where partner_id = cast(:id as uuid)"), {"id": pid})
                conn.execute(text("delete from partners where id = cast(:id as uuid)"), {"id": pid})
            for uid in list(self.user_ids):
                conn.execute(text("delete from users where id = cast(:id as uuid)"), {"id": uid})
            for email in list(self.user_emails):
                row = conn.execute(text("select id::text as id from users where email=:e"), {"e": email}).mappings().first()
                if row:
                    conn.execute(text("delete from partners where user_id = cast(:id as uuid)"), {"id": row["id"]})
                    conn.execute(text("delete from users where id = cast(:id as uuid)"), {"id": row["id"]})


@pytest.fixture()
def fx():
    f = Fx()
    try:
        yield f
    finally:
        f.cleanup()


def _reseller_payload(**overrides):
    base = {
        "type": "reseller",
        "applicantKind": "business",
        "businessName": "Acme Resell Pvt Ltd",
        "contactEmail": "owner@acmeresell.test",
        "contactPhone": "9876543210",
        "businessAddress": "12 Market Road, Nagpur, MH 440001",
        "city": "Nagpur",
        "state": "MH",
        "pan": "ABCDE1234F",
        "ifsc": "HDFC0001234",
        "accountLast4": "1234",
        "gstin": "27ABCDE1234F1Z5",
        "acceptAgreement": True,
    }
    base.update(overrides)
    return base


def _make_user_client(fx, prefix="res"):
    email = f"{prefix}-{fx.token}-{uuid.uuid4().hex[:6]}@example.test"
    fx.track_user(email)
    sql("insert into users (email, role) values (:e, 'customer') on conflict (email) do nothing", e=email)
    return email, login(email)


def test_reseller_apply_requires_business_name(fx):
    email, client = _make_user_client(fx)
    r = client.post("/api/partner/apply", json=_reseller_payload(businessName=""))
    assert r.status_code == 400
    assert "Business name" in r.text


def test_reseller_apply_requires_business_email(fx):
    email, client = _make_user_client(fx)
    r = client.post("/api/partner/apply", json=_reseller_payload(contactEmail=""))
    assert r.status_code == 400
    assert "business email" in r.text.lower()


def test_reseller_apply_requires_business_phone(fx):
    email, client = _make_user_client(fx)
    r = client.post("/api/partner/apply", json=_reseller_payload(contactPhone=""))
    assert r.status_code == 400
    assert "business phone" in r.text.lower()


def test_reseller_apply_requires_business_address(fx):
    email, client = _make_user_client(fx)
    r = client.post("/api/partner/apply", json=_reseller_payload(businessAddress=""))
    assert r.status_code == 400
    assert "Business address" in r.text


def test_reseller_apply_requires_gstin_still(fx):
    email, client = _make_user_client(fx)
    r = client.post("/api/partner/apply", json=_reseller_payload(gstin=""))
    assert r.status_code == 400
    assert "GSTIN" in r.text


def test_reseller_apply_succeeds_with_complete_business_details(fx):
    email, client = _make_user_client(fx)
    r = client.post("/api/partner/apply", json=_reseller_payload())
    assert r.status_code == 200, r.text
    row = sql("""select p.id::text as id, p.type::text as type, p.business_name, p.contact_email, p.contact_phone,
                        p.business_address, p.gstin, p.gstin_verification_status, p.user_id::text as user_id
                 from partners p join users u on u.id=p.user_id where u.email=:e""", e=email)
    assert row["type"] == "reseller"
    assert row["business_name"] == "Acme Resell Pvt Ltd"
    assert row["contact_email"] == "owner@acmeresell.test"
    assert row["contact_phone"] == "9876543210"
    assert row["business_address"] == "12 Market Road, Nagpur, MH 440001"
    assert row["gstin"] == "27ABCDE1234F1Z5"
    assert row["gstin_verification_status"] == "pending_verification"
    fx.partner_ids.add(row["id"])
    fx.user_ids.add(row["user_id"])

def _make_reseller_partner(fx, *, status="active", gstin_status="verified"):
    email = f"reseller-{fx.token}-{uuid.uuid4().hex[:6]}@example.test"
    fx.track_user(email)
    with engine().begin() as conn:
        uid = conn.execute(text("insert into users (email, role) values (:e, 'reseller') returning id::text as id"), {"e": email}).mappings().one()["id"]
        pid = conn.execute(text("""
            insert into partners (user_id, code, type, status, city, state, pan, gstin, gstin_verification_status,
                                  bank_ifsc, bank_account_last4, agreement_version, agreement_accepted_at,
                                  commission_bps, service_fee_bps, business_name, contact_email, contact_phone, business_address)
            values (cast(:uid as uuid), :code, 'reseller', :status, 'Nagpur', 'MH', 'ABCDE1234F', '27ABCDE1234F1Z5', :gs,
                    'HDFC0001234', '1234', 'v1', now(), 1000, 0, 'Acme Resell', :ce, '9876543210', '12 Market Road')
            returning id::text as id
        """), {"uid": uid, "code": f"HSP-R-{uuid.uuid4().hex[:8].upper()}", "status": status, "gs": gstin_status, "ce": f"biz-{uuid.uuid4().hex[:4]}@acmeresell.test"}).mappings().one()["id"]
    fx.partner_ids.add(pid)
    fx.user_ids.add(uid)
    return {"id": pid, "user_id": uid, "email": email}


def _invoice_payload(**overrides):
    base = {
        "buyerName": "End Customer Pvt Ltd",
        "buyerEmail": "buyer@endcustomer.test",
        "buyerPhone": "9998887776",
        "buyerAddress": "99 Buyer Street, Pune, MH 411001",
        "buyerGstin": "",
        "buyerStateCode": "27",
        "placeOfSupplyStateCode": "27",
        "placeOfSupplyName": "Maharashtra",
        "issueDate": "2026-04-01",
        "notes": "Test invoice",
        "items": [
            {"description": "Custom Hamper", "hsnSac": "DEMO-HSN-0000", "uom": "NOS", "quantity": 2, "unitPricePaise": 10000, "discountPaise": 0, "taxRateBps": 1800},
            {"description": "Gift Card", "hsnSac": "DEMO-SAC-0000", "uom": "NOS", "quantity": 1, "unitPricePaise": 5000, "discountPaise": 0, "taxRateBps": 0},
        ],
    }
    base.update(overrides)
    return base


def test_reseller_invoice_requires_active_verified_reseller(fx):
    # not a reseller partner - regular customer (no partner role)
    email, client = _make_user_client(fx, prefix="cust")
    r = client.post("/api/partner/invoices", json=_invoice_payload())
    assert r.status_code == 403


def test_unverified_reseller_cannot_create_invoice(fx, monkeypatch):
    monkeypatch.setenv("RESELLER_INVOICE_DEMO_MODE", "1")
    p = _make_reseller_partner(fx, status="active", gstin_status="pending_verification")
    client = login(p["email"])
    r = client.post("/api/partner/invoices", json=_invoice_payload())
    assert r.status_code == 400
    assert "verified" in r.text.lower()


def test_verified_reseller_can_create_and_view_invoice(fx, monkeypatch):
    monkeypatch.setenv("RESELLER_INVOICE_DEMO_MODE", "1")
    p = _make_reseller_partner(fx, status="active", gstin_status="verified")
    client = login(p["email"])
    r = client.post("/api/partner/invoices", json=_invoice_payload())
    assert r.status_code == 200, r.text
    body = r.json()
    fx.invoice_ids.add(body["id"])
    assert body["number"].startswith("HSP-RINV-DEMO-")
    # totals: (2*10000)=20000 tax 3600 + (1*5000)=5000 tax 0 => subtotal 25000 tax 3600 total 28600
    assert body["totalPaise"] == 28600

    lst = client.get("/api/partner/invoices")
    assert lst.status_code == 200
    ids = [x["id"] for x in lst.json()["invoices"]]
    assert body["id"] in ids

    detail = client.get(f"/api/partner/invoices/{body['id']}")
    assert detail.status_code == 200
    d = detail.json()
    assert d["invoice"]["isDemo"] is True
    assert "NOT A TAX INVOICE" in d["invoice"]["demoWatermark"]
    assert d["invoice"]["demoWatermark"].startswith("DEMO")
    assert d["invoice"]["taxMode"] == "intra_cgst_sgst"
    assert d["invoice"]["cgstPaise"] == 1800
    assert d["invoice"]["sgstPaise"] == 1800
    assert d["invoice"]["igstPaise"] == 0
    assert d["invoice"]["totalPaise"] == 28600
    assert len(d["items"]) == 2

def test_reseller_cannot_access_other_reseller_invoice(fx, monkeypatch):
    monkeypatch.setenv("RESELLER_INVOICE_DEMO_MODE", "1")
    p1 = _make_reseller_partner(fx, status="active", gstin_status="verified")
    p2 = _make_reseller_partner(fx, status="active", gstin_status="verified")
    c1 = login(p1["email"])
    c2 = login(p2["email"])
    r = c1.post("/api/partner/invoices", json=_invoice_payload())
    assert r.status_code == 200, r.text
    inv = r.json()
    fx.invoice_ids.add(inv["id"])

    # other reseller cannot read
    r2 = c2.get(f"/api/partner/invoices/{inv['id']}")
    assert r2.status_code == 400
    assert "not found" in r2.text.lower()

    # list does not leak
    lst2 = c2.get("/api/partner/invoices")
    assert lst2.status_code == 200
    assert all(x["id"] != inv["id"] for x in lst2.json()["invoices"])


def test_reseller_invoice_creation_does_not_create_commission(fx, monkeypatch):
    monkeypatch.setenv("RESELLER_INVOICE_DEMO_MODE", "1")
    p = _make_reseller_partner(fx, status="active", gstin_status="verified")
    client = login(p["email"])
    before = sql("select count(*)::int as n from commission_ledger where partner_id = cast(:id as uuid)", id=p["id"])["n"]
    r = client.post("/api/partner/invoices", json=_invoice_payload())
    assert r.status_code == 200, r.text
    fx.invoice_ids.add(r.json()["id"])
    after = sql("select count(*)::int as n from commission_ledger where partner_id = cast(:id as uuid)", id=p["id"])["n"]
    assert after == before
