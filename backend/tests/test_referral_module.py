"""Focused referral/lead attribution coverage for partner leads, conversion and contracts."""
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from app.db import engine
from app.services import partners
from app.services.common import dedupe_key
from conftest import login, make_user, sql


class _Fx:
    def __init__(self):
        self.token = uuid.uuid4().hex[:12]
        self.user_emails = set()
        self.user_ids = set()
        self.customer_emails = set()
        self.customer_ids = set()
        self.partner_ids = set()
        self.lead_ids = set()
        self.order_ids = set()
        self.order_numbers = set()
        self.quote_ids = set()
        self.quote_numbers = set()
        self.contract_ids = set()
        self.product = None

    def track_user(self, email, uid=None):
        if email:
            self.user_emails.add(str(email))
        if uid is not None:
            self.user_ids.add(str(uid))
        return email

    def track_customer(self, customer):
        if customer is not None:
            self.customer_ids.add(str(customer["id"]))
            if customer.get("email"):
                self.customer_emails.add(str(customer["email"]))
        return customer

    def track_partner(self, partner):
        if partner is not None:
            self.partner_ids.add(str(partner["id"]))
        return partner

    def track_lead(self, lead_id):
        if lead_id is not None:
            self.lead_ids.add(str(lead_id))
        return lead_id

    def track_order(self, order_id, number=None):
        if order_id is not None:
            self.order_ids.add(str(order_id))
        if number:
            self.order_numbers.add(str(number))
        return order_id

    def track_quote(self, quote_id, number=None):
        if quote_id is not None:
            self.quote_ids.add(str(quote_id))
        if number:
            self.quote_numbers.add(str(number))
        return quote_id

    def track_contract(self, contract_id):
        if contract_id is not None:
            self.contract_ids.add(str(contract_id))
        return contract_id


def _rows(q: str, **p):
    with engine().connect() as c:
        return [dict(r) for r in c.execute(text(q), p).mappings().all()]


def _cleanup(fx: _Fx):
    token_like = f"%{fx.token}%"
    with engine().begin() as c:
        def all_ids(q, **p):
            return [str(r["id"]) for r in c.execute(text(q), p).mappings().all()]

        def run(q, **p):
            c.execute(text(q), p)

        user_ids = set(fx.user_ids)
        if fx.user_emails:
            user_ids.update(all_ids(
                "select id::text as id from users where email = any(cast(:es as text[]))",
                es=sorted(fx.user_emails),
            ))

        customer_ids = set(fx.customer_ids)
        customer_ids.update(all_ids(
            "select id::text as id from customers where email ilike :p", p=token_like,
        ))
        customer_emails = set(fx.customer_emails)
        if customer_ids:
            customer_emails.update(all_ids(
                "select email as id from customers where id = any(cast(:ids as uuid[]))",
                ids=sorted(customer_ids),
            ))
        customer_emails.discard(None)

        partner_ids = set(fx.partner_ids)
        partner_ids.update(all_ids(
            "select id::text as id from partners where code ilike :p", p=token_like,
        ))

        order_ids = set(fx.order_ids)
        order_numbers = set(fx.order_numbers)
        if customer_ids:
            order_ids.update(all_ids(
                "select id::text as id from orders where customer_id = any(cast(:ids as uuid[]))",
                ids=sorted(customer_ids),
            ))
        if order_numbers:
            order_ids.update(all_ids(
                "select id::text as id from orders where number = any(cast(:ns as text[]))",
                ns=sorted(order_numbers),
            ))

        quote_ids = set(fx.quote_ids)
        quote_numbers = set(fx.quote_numbers)
        if customer_ids:
            quote_ids.update(all_ids(
                "select id::text as id from quotations where customer_id = any(cast(:ids as uuid[]))",
                ids=sorted(customer_ids),
            ))
        if quote_numbers:
            quote_ids.update(all_ids(
                "select id::text as id from quotations where number = any(cast(:ns as text[]))",
                ns=sorted(quote_numbers),
            ))

        contract_ids = set(fx.contract_ids)
        if customer_ids:
            contract_ids.update(all_ids(
                "select id::text as id from account_contracts where customer_id = any(cast(:ids as uuid[]))",
                ids=sorted(customer_ids),
            ))

        lead_ids = set(fx.lead_ids)
        if customer_ids:
            lead_ids.update(all_ids(
                "select id::text as id from leads where customer_id = any(cast(:ids as uuid[]))",
                ids=sorted(customer_ids),
            ))
        if partner_ids:
            lead_ids.update(all_ids(
                "select id::text as id from leads where partner_id = any(cast(:ids as uuid[]))",
                ids=sorted(partner_ids),
            ))

        payment_ids = set()
        line_ids = set()
        ledger_ids = set()
        if order_ids:
            ids = sorted(order_ids)
            payment_ids.update(all_ids(
                "select id::text as id from payments where order_id = any(cast(:ids as uuid[]))", ids=ids,
            ))
            line_ids.update(all_ids(
                "select id::text as id from order_lines where order_id = any(cast(:ids as uuid[]))", ids=ids,
            ))
            ledger_ids.update(all_ids(
                "select id::text as id from commission_ledger where order_id = any(cast(:ids as uuid[]))", ids=ids,
            ))
        if fx.product and fx.product.get("id"):
            line_ids.update(all_ids(
                "select id::text as id from order_lines where product_id = :id", id=fx.product["id"],
            ))

        notification_ids = set()
        recipients = sorted(fx.user_emails | customer_emails)
        if recipients:
            notification_ids.update(all_ids(
                "select id::text as id from notifications where recipient = any(cast(:es as text[]))",
                es=recipients,
            ))
        if order_numbers:
            notification_ids.update(all_ids(
                "select id::text as id from notifications "
                "where payload->>'order' = any(cast(:ns as text[])) "
                "or payload->>'orderNumber' = any(cast(:ns as text[]))",
                ns=sorted(order_numbers),
            ))
        if quote_numbers:
            notification_ids.update(all_ids(
                "select id::text as id from notifications where payload->>'quote' = any(cast(:ns as text[]))",
                ns=sorted(quote_numbers),
            ))

        audit_ids = set()
        if user_ids:
            ids = sorted(user_ids)
            audit_ids.update(all_ids(
                "select id::text as id from audit_events where actor_id = any(cast(:ids as uuid[])) "
                "or (entity = 'user' and entity_id = any(cast(:tids as text[])))",
                ids=ids, tids=ids,
            ))
        for entity, ids in (
            ("lead", lead_ids),
            ("order", order_ids),
            ("quotation", quote_ids),
            ("account_contract", contract_ids),
            ("partner", partner_ids),
            ("customer", customer_ids),
        ):
            if ids:
                audit_ids.update(all_ids(
                    "select id::text as id from audit_events where entity = :e "
                    "and entity_id = any(cast(:ids as text[]))",
                    e=entity, ids=sorted(ids),
                ))

        if notification_ids:
            run("delete from notifications where id = any(cast(:ids as uuid[]))", ids=sorted(notification_ids))
        if audit_ids:
            run("delete from audit_events where id = any(cast(:ids as uuid[]))", ids=sorted(audit_ids))
        if user_ids:
            run("delete from sessions where user_id = any(cast(:ids as uuid[]))", ids=sorted(user_ids))
        if fx.user_emails:
            run("delete from otp_codes where identifier = any(cast(:es as text[]))", es=sorted(fx.user_emails))
        if ledger_ids:
            run("delete from commission_ledger where id = any(cast(:ids as uuid[]))", ids=sorted(ledger_ids))
        if payment_ids:
            run("delete from payments where id = any(cast(:ids as uuid[]))", ids=sorted(payment_ids))
        if line_ids:
            run("delete from order_lines where id = any(cast(:ids as uuid[]))", ids=sorted(line_ids))
        if order_ids:
            run("delete from orders where id = any(cast(:ids as uuid[]))", ids=sorted(order_ids))
        if quote_ids:
            run("delete from quotation_lines where quotation_id = any(cast(:ids as uuid[]))", ids=sorted(quote_ids))
            run("delete from quotations where id = any(cast(:ids as uuid[]))", ids=sorted(quote_ids))
        if contract_ids:
            run("delete from account_contracts where id = any(cast(:ids as uuid[]))", ids=sorted(contract_ids))
        if lead_ids:
            run("delete from leads where id = any(cast(:ids as uuid[]))", ids=sorted(lead_ids))
        if customer_ids:
            run("delete from customers where id = any(cast(:ids as uuid[]))", ids=sorted(customer_ids))
        if partner_ids:
            run("delete from partners where id = any(cast(:ids as uuid[]))", ids=sorted(partner_ids))
        if user_ids:
            run("delete from users where id = any(cast(:ids as uuid[]))", ids=sorted(user_ids))
        if fx.product and fx.product.get("id"):
            run("delete from products where id = :id and sku = :sku", id=fx.product["id"], sku=fx.product["sku"])


@pytest.fixture
def fx():
    state = _Fx()
    try:
        yield state
    finally:
        _cleanup(state)


def _user(fx: _Fx, role: str, *, phone: str | None = None, gstin: str | None = None):
    email = fx.track_user(make_user(role))
    uid = sql("select id::text as id from users where email = :e", e=email)["id"]
    if phone is not None or gstin is not None:
        sql("update users set phone = :p, gstin = :g where id = cast(:u as uuid)",
            p=phone, g=gstin, u=uid)
    fx.user_ids.add(str(uid))
    return email, uid


_PARTNER_ROLE = {"associate": "associate", "franchise": "franchise", "enterprise": "enterprise_partner"}


def _partner(fx: _Fx, *, status: str = "active", partner_type: str = "associate",
             gstin: str | None = "27ABCDE1234F1Z5", contact_email: str | None = None,
             contact_phone: str | None = None, phone: str | None = None, user_gstin: str | None = None):
    email, uid = _user(fx, _PARTNER_ROLE[partner_type], phone=phone, gstin=user_gstin)
    # Give each test partner its own login domain so unrelated @hsp.test buyers
    # are not mistaken for colleagues at the partner's company.
    fx.user_emails.discard(email)
    email = f"partner-{uid[:8]}@{fx.token}-partner.test"
    fx.track_user(email)
    sql("update users set email = :e where id = cast(:u as uuid)", e=email, u=uid)
    code = f"HSP-R-{fx.token.upper()}-{uuid.uuid4().hex[:4].upper()}"
    row = sql(
        """insert into partners (user_id, code, type, status, city, state, pan, gstin, contact_email, contact_phone,
                                 bank_ifsc, bank_account_last4, agreement_version, agreement_accepted_at,
                                 kyc_verified_at, commission_bps, service_fee_bps)
           values (cast(:u as uuid), :c, cast(:t as partner_type), cast(:s as partner_status), 'Nagpur', 'MH',
                   'ABCDE1234F', :g, :ce, :cp, 'HDFC0001234', '1234', 'HSP-PA-2026.1', now(), now(), 1000, 0)
           returning id::text as id, code""",
        u=uid, c=code, t=partner_type, s=status, g=gstin, ce=contact_email, cp=contact_phone,
    )
    partner = {"id": row["id"], "code": row["code"], "email": email, "user_id": uid,
               "type": partner_type, "gstin": gstin, "contact_email": contact_email,
               "contact_phone": contact_phone}
    fx.track_partner(partner)
    return partner


def _customer(fx: _Fx, *, email: str | None = None, kind: str = "organisation",
              name: str = "Referral Test Buyer", key_account: bool = False, user_id: str | None = None,
              phone: str | None = None, gstin: str | None = None):
    email = (email or f"buyer-{uuid.uuid4().hex[:8]}@{fx.token}.test").strip().lower()
    row = sql(
        """insert into customers (user_id, kind, name, email, phone, gstin, dedupe_key, is_national_key_account)
           values (cast(:u as uuid), :k, :n, :e, :ph, :g, :d, :ka)
           returning id::text as id, email, phone, gstin, user_id::text as user_id""",
        u=user_id, k=kind, n=name, e=email, ph=phone, g=gstin, d=dedupe_key(email, kind), ka=key_account,
    )
    customer = {"id": row["id"], "email": row["email"], "phone": row["phone"], "gstin": row["gstin"],
                "user_id": row["user_id"]}
    fx.track_customer(customer)
    return customer


def _order(fx: _Fx, customer, partner, *, subtotal_paise: int = 100_000):
    number = f"REF-{fx.token.upper()}-{uuid.uuid4().hex[:6].upper()}"
    row = sql(
        """insert into orders (number, customer_id, partner_id, subtotal_paise, gst_paise, total_paise)
           values (:n, cast(:c as uuid), cast(:p as uuid), :s, 0, :s)
           returning id::text as id""",
        n=number, c=customer["id"], p=partner["id"], s=subtotal_paise,
    )
    fx.track_order(row["id"], number)
    return {"id": row["id"], "customer_id": customer["id"], "partner_id": partner["id"],
            "subtotal_paise": subtotal_paise}


def _accrue(order):
    with engine().begin() as conn:
        return partners.accrue_commission(conn, order, 1000)


def _ledger_count(order_id: str) -> int:
    return sql("select count(*)::int as n from commission_ledger where order_id = cast(:o as uuid)",
               o=order_id)["n"]


def _verdict(partner, customer):
    with engine().connect() as conn:
        return partners.self_referral_verdict(conn, partner, customer)


def _audit_action(order_id: str, action: str):
    return sql(
        """select after from audit_events
           where entity = 'order' and entity_id = :id and action = :a
           order by created_at desc limit 1""",
        id=order_id, a=action,
    )


def _lead(fx: _Fx, customer_id: str, partner_id: str, *, expired: bool = False, status: str = "registered"):
    row = sql(
        """insert into leads (customer_id, partner_id, source, status, protection_expires_at)
           values (cast(:c as uuid), cast(:p as uuid), 'referral-test', cast(:s as lead_status),
                   now() + make_interval(days => :d))
           returning id::text as id""",
        c=customer_id, p=partner_id, s=status, d=-1 if expired else 90,
    )
    fx.track_lead(row["id"])
    return row["id"]


def _contract(fx: _Fx, customer_id: str, partner_id: str, created_by: str):
    row = sql(
        """insert into account_contracts (customer_id, partner_id, starts_at, ends_at,
                                           renewal_commission_bps, status, created_by)
           values (cast(:c as uuid), cast(:p as uuid), now() - interval '1 day', now() + interval '30 days',
                   500, 'active', cast(:u as uuid))
           returning id::text as id""",
        c=customer_id, p=partner_id, u=created_by,
    )
    fx.track_contract(row["id"])
    return row["id"]


def _product(fx: _Fx):
    token = uuid.uuid4().hex[:10]
    product = {
        "id": f"ref-product-{token}",
        "sku": f"REF-{token.upper()}",
        "slug": f"ref-product-{token}",
        "name": f"Referral Product {token}",
    }
    sql(
        """insert into products (id, sku, slug, name, division, budget_band, category_slug,
                                 price_paise, gst_rate_bps, active)
           values (:id, :sku, :slug, :name, 'corporate', 'under_500', 'stationery', 100000, 1800, true)""",
        **product,
    )
    fx.product = product
    return product


def test_register_lead_success_and_duplicate_email_and_domain(fx):
    partner = _partner(fx)
    client = login(partner["email"])
    domain = f"acme-{fx.token}.test"
    email = f"buyer@{domain}"

    created = client.post("/api/partner/leads", json={
        "name": "Acme Buyer", "email": email, "kind": "organisation", "source": "referral",
    })
    assert created.status_code == 200, created.text
    lead_id = fx.track_lead(created.json()["id"])
    row = sql(
        """select l.status::text as status, l.protection_expires_at > now() + interval '89 days' as protected,
                  c.dedupe_key, c.email as customer_email
           from leads l join customers c on c.id = l.customer_id
           where l.id = cast(:id as uuid)""",
        id=lead_id,
    )
    assert row["status"] == "registered"
    assert row["protected"] is True
    assert row["dedupe_key"] == f"domain:{domain}"
    assert row["customer_email"] == email

    duplicate = client.post("/api/partner/leads", json={"name": "Acme Buyer", "email": email, "kind": "organisation"})
    assert duplicate.status_code == 400
    assert "already registered" in duplicate.json()["detail"].lower()

    same_domain = client.post("/api/partner/leads", json={
        "name": "Acme Buyer 2", "email": f"other@{domain}", "kind": "organisation",
    })
    assert same_domain.status_code == 400
    assert "already registered" in same_domain.json()["detail"].lower()

    count = sql(
        """select count(*)::int as n from leads l join customers c on c.id = l.customer_id
           where c.dedupe_key = :d""",
        d=f"domain:{domain}",
    )
    assert count["n"] == 1


def test_key_account_refusal_and_partner_isolation(fx):
    partner_a = _partner(fx)
    partner_b = _partner(fx)
    client_a = login(partner_a["email"])
    client_b = login(partner_b["email"])

    key_email = f"key-{fx.token}@corp-{fx.token}.test"
    key_customer = _customer(fx, email=key_email, key_account=True)
    refused = client_a.post("/api/partner/leads", json={
        "name": "Key Account", "email": key_email, "kind": "organisation",
    })
    assert refused.status_code == 400
    assert "national key account" in refused.json()["detail"].lower()
    assert sql("select count(*)::int as n from leads where customer_id = cast(:c as uuid)",
               c=key_customer["id"])["n"] == 0

    buyer_email = f"buyer-{fx.token}@isolation-{fx.token}.test"
    created = client_a.post("/api/partner/leads", json={
        "name": "Isolation Buyer", "email": buyer_email, "kind": "organisation",
    })
    assert created.status_code == 200, created.text
    lead_id = fx.track_lead(created.json()["id"])

    visible_to_b = client_b.get("/api/partner/leads").json()["leads"]
    assert all(lead["email"] != buyer_email for lead in visible_to_b)

    stolen = client_b.post("/api/partner/leads", json={
        "name": "Isolation Buyer", "email": buyer_email, "kind": "organisation",
    })
    assert stolen.status_code == 400
    assert "protected by another partner" in stolen.json()["detail"].lower()
    owner = sql("select partner_id::text as partner_id from leads where id = cast(:id as uuid)", id=lead_id)
    assert owner["partner_id"] == partner_a["id"]

    other_email = f"other-{fx.token}@b-{fx.token}.test"
    other = client_b.post("/api/partner/leads", json={
        "name": "B Buyer", "email": other_email, "kind": "organisation",
    })
    assert other.status_code == 200, other.text
    fx.track_lead(other.json()["id"])
    visible_to_a = client_a.get("/api/partner/leads").json()["leads"]
    assert all(lead["email"] != other_email for lead in visible_to_a)


def test_attribution_active_expired_inactive_and_direct(fx):
    active_partner = _partner(fx)
    suspended_partner = _partner(fx, status="suspended")

    active_customer = _customer(fx)
    _lead(fx, active_customer["id"], active_partner["id"])
    with engine().connect() as conn:
        lead = partners.active_lead_for(conn, active_customer["id"])
        attribution = partners.attribution_for(conn, active_customer["id"])
    assert lead["partner_id"] == active_partner["id"]
    assert attribution["partner_id"] == active_partner["id"]
    assert attribution["basis"] == "lead"
    assert attribution["channel"] == "associate"
    assert attribution["lead_partner_id"] == active_partner["id"]

    expired_customer = _customer(fx)
    expired_lead = _lead(fx, expired_customer["id"], active_partner["id"], expired=True)
    with engine().connect() as conn:
        assert partners.active_lead_for(conn, expired_customer["id"]) is None
        expired_attribution = partners.attribution_for(conn, expired_customer["id"])
    assert expired_attribution == {
        "partner_id": None, "channel": "direct", "partner": None,
        "basis": "direct", "lead_partner_id": None,
    }
    status = sql("select status::text as status from leads where id = cast(:id as uuid)", id=expired_lead)
    assert status["status"] == "registered"  # Expiry is timestamp-based; no status job is implied.

    inactive_customer = _customer(fx)
    _lead(fx, inactive_customer["id"], suspended_partner["id"])
    with engine().connect() as conn:
        inactive_attribution = partners.attribution_for(conn, inactive_customer["id"])
    assert inactive_attribution["partner_id"] is None
    assert inactive_attribution["basis"] == "direct"
    assert inactive_attribution["lead_partner_id"] == suspended_partner["id"]

    direct_customer = _customer(fx)
    with engine().connect() as conn:
        direct_attribution = partners.attribution_for(conn, direct_customer["id"])
    assert direct_attribution == {
        "partner_id": None, "channel": "direct", "partner": None,
        "basis": "direct", "lead_partner_id": None,
    }


def test_renewal_contract_attribution(fx):
    partner = _partner(fx)
    _, finance_id = _user(fx, "hsp_finance")
    customer = _customer(fx)
    _lead(fx, customer["id"], partner["id"], expired=True, status="converted")
    _contract(fx, customer["id"], partner["id"], finance_id)

    with engine().connect() as conn:
        attribution = partners.attribution_for(conn, customer["id"])
    assert attribution["partner_id"] == partner["id"]
    assert attribution["basis"] == "contract"
    assert attribution["channel"] == "associate"
    assert attribution["lead_partner_id"] == partner["id"]
    assert attribution["partner"] == {"commission_bps": 500, "service_fee_bps": 0}


def test_online_checkout_converts_lead_and_preserves_contract_eligibility(fx):
    product = _product(fx)
    partner = _partner(fx)
    partner_client = login(partner["email"])
    buyer_email, buyer_uid = _user(fx, "customer")
    customer = _customer(fx, email=buyer_email, kind="individual", user_id=buyer_uid)

    lead = partner_client.post("/api/partner/leads", json={
        "name": "Online Buyer", "email": buyer_email, "kind": "individual",
    })
    assert lead.status_code == 200, lead.text
    lead_id = fx.track_lead(lead.json()["id"])

    buyer = login(buyer_email)
    checkout = buyer.post("/api/checkout", json={
        "clientRef": f"ref-{uuid.uuid4().hex[:16]}",
        "customer": {"fullName": "Online Buyer", "email": buyer_email, "phone": "9876543210"},
        "address": {"line1": "1 Test Road", "city": "Pune", "state": "Maharashtra", "pincode": "411001"},
        "items": [{"productId": product["id"], "quantity": 1}],
    })
    assert checkout.status_code == 200, checkout.text
    number = checkout.json()["orderNumber"]
    order = sql(
        """select id::text as id, partner_id::text as partner_id, source
           from orders where number = :n""",
        n=number,
    )
    fx.track_order(order["id"], number)
    assert order["partner_id"] == partner["id"]
    assert order["source"] == "online"

    converted = sql("select status::text as status from leads where id = cast(:id as uuid)", id=lead_id)
    assert converted["status"] == "converted"
    ledger = sql("select count(*)::int as n from commission_ledger where order_id = cast(:o as uuid)", o=order["id"])
    assert ledger["n"] == 1

    finance = login(_user(fx, "hsp_finance")[0])
    contract = finance.post("/api/admin/contracts", json={
        "customerEmail": customer["email"],
        "partnerCode": partner["code"],
        "months": 12,
        "renewalCommissionBps": 500,
    })
    assert contract.status_code == 200, contract.text
    contract_id = fx.track_contract(contract.json()["id"])
    row = sql("select status from account_contracts where id = cast(:id as uuid)", id=contract_id)
    assert row["status"] == "active"


def test_quote_acceptance_converts_lead(fx):
    product = _product(fx)
    partner = _partner(fx)
    partner_client = login(partner["email"])
    buyer_email, buyer_uid = _user(fx, "customer")
    customer = _customer(fx, email=buyer_email, kind="individual", user_id=buyer_uid)

    lead = partner_client.post("/api/partner/leads", json={
        "name": "Quote Buyer", "email": buyer_email, "kind": "individual",
    })
    assert lead.status_code == 200, lead.text
    lead_id = fx.track_lead(lead.json()["id"])

    quote = partner_client.post("/api/partner/quotes", json={
        "customerId": customer["id"],
        "lines": f"{product['sku']}, 100",
    })
    assert quote.status_code == 200, quote.text
    number = quote.json()["number"]
    quote_row = sql("select id::text as id from quotations where number = :n", n=number)
    fx.track_quote(quote_row["id"], number)

    sent = partner_client.post(f"/api/partner/quotes/{number}/send")
    assert sent.status_code == 200, sent.text
    accepted = login(buyer_email).post(f"/api/my/quotes/{number}/accept")
    assert accepted.status_code == 200, accepted.text
    order = sql(
        """select id::text as id, partner_id::text as partner_id
           from orders where number = :n""",
        n=accepted.json()["orderNumber"],
    )
    fx.track_order(order["id"], accepted.json()["orderNumber"])
    assert order["partner_id"] == partner["id"]
    assert sql("select status::text as status from leads where id = cast(:id as uuid)",
               id=lead_id)["status"] == "converted"
    assert sql("select count(*)::int as n from commission_ledger where order_id = cast(:o as uuid)",
               o=order["id"])["n"] == 1


def test_concurrent_organisation_domain_registration_creates_one_lead(fx):
    partner = _partner(fx)
    user = SimpleNamespace(id=partner["user_id"], email=partner["email"], role="associate")
    domain = f"concurrent-{fx.token}.test"
    barrier = threading.Barrier(2)

    def attempt(email):
        barrier.wait(timeout=10)
        try:
            with engine().begin() as conn:
                partners.register_lead(conn, user, name="Concurrent Co", email=email, kind="organisation")
            return "ok"
        except Exception:
            return "blocked"

    emails = [f"first@{domain}", f"second@{domain}"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, emails))
    assert sorted(results) == ["blocked", "ok"]

    leads = _rows(
        """select l.id::text as id, c.id::text as customer_id
           from leads l join customers c on c.id = l.customer_id
           where c.dedupe_key = :d""",
        d=f"domain:{domain}",
    )
    assert len(leads) == 1
    fx.track_lead(leads[0]["id"])
    for customer in _rows("select id::text as id, email from customers where dedupe_key = :d",
                          d=f"domain:{domain}"):
        fx.track_customer(customer)


# ── Self-referral prevention ──

@pytest.mark.parametrize("partner_type", ["associate", "enterprise"])
@pytest.mark.parametrize("signal", [
    "login_email", "business_email", "corporate_domain", "mobile", "gstin", "linked_account",
])
def test_self_referral_blocks_commission_for_identity_signal(fx, partner_type, signal):
    domain = f"self-{signal}-{fx.token}.test"
    customer_args = {"kind": "individual"}
    if signal == "login_email":
        partner = _partner(fx, partner_type=partner_type, gstin=None)
        customer_args["email"] = partner["email"]
    elif signal == "business_email":
        partner = _partner(fx, partner_type=partner_type, gstin=None, contact_email=f"owner@{domain}")
        customer_args["email"] = f"owner@{domain}"
    elif signal == "corporate_domain":
        partner = _partner(fx, partner_type=partner_type, gstin=None, contact_email=f"owner@{domain}")
        customer_args["email"] = f"buyer@{domain}"
    elif signal == "mobile":
        partner = _partner(fx, partner_type=partner_type, gstin=None, phone="9876501234")
        customer_args.update({"email": f"buyer@{domain}", "phone": "9876501234"})
    elif signal == "gstin":
        partner = _partner(fx, partner_type=partner_type, gstin="27ABCDE1234F1Z5")
        customer_args.update({"email": f"buyer@{domain}", "gstin": "27ABCDE1234F1Z5"})
    else:  # linked_account
        partner = _partner(fx, partner_type=partner_type, gstin=None)
        customer_args.update({"email": f"buyer@{domain}", "user_id": partner["user_id"]})

    customer = _customer(fx, **customer_args)
    verdict = _verdict(partner, customer)
    assert verdict["match"] is True, verdict
    assert signal in verdict["signals"], verdict

    order = _order(fx, customer, partner)
    result = _accrue(order)
    assert result["match"] is True

    if signal == "corporate_domain":
        # A colleague at the same company must be reviewed, not silently treated as the partner.
        assert verdict["requires_review"] is True
        assert verdict["exact_signals"] == []
        row = sql(
            """select status::text as status from commission_ledger
               where order_id = cast(:o as uuid)
               order by created_at desc, id desc limit 1""",
            o=order["id"],
        )
        assert row is not None
        assert row["status"] == "under_review"
        assert _audit_action(order["id"], "commission.self_referral_review") is not None
    else:
        assert _ledger_count(order["id"]) == 0
        assert verdict["requires_review"] is False
        assert _audit_action(order["id"], "commission.self_referral_blocked") is not None


@pytest.mark.parametrize("partner_type", ["associate", "enterprise"])
def test_public_email_domain_does_not_block_commission(fx, partner_type):
    local = uuid.uuid4().hex[:8]
    partner = _partner(fx, partner_type=partner_type, gstin=None,
                       contact_email=f"owner{local}@gmail.com")
    customer = _customer(fx, email=f"buyer{local}@gmail.com")

    verdict = _verdict(partner, customer)
    assert verdict["match"] is False, verdict

    order = _order(fx, customer, partner)
    assert _accrue(order) is None
    assert _ledger_count(order["id"]) == 1


@pytest.mark.parametrize("partner_type", ["associate", "enterprise"])
def test_partner_own_checkout_is_allowed_but_earns_no_commission(fx, partner_type):
    product = _product(fx)
    partner = _partner(fx, partner_type=partner_type, gstin=None)
    customer = _customer(fx, email=partner["email"], kind="individual",
                         user_id=partner["user_id"], phone="9876543210")
    lead_id = _lead(fx, customer["id"], partner["id"])

    checkout = login(partner["email"]).post("/api/checkout", json={
        "clientRef": f"self-{uuid.uuid4().hex[:16]}",
        "customer": {"fullName": "Partner Buyer", "email": partner["email"], "phone": "9876543210"},
        "address": {"line1": "1 Test Road", "city": "Pune", "state": "Maharashtra", "pincode": "411001"},
        "items": [{"productId": product["id"], "quantity": 1}],
    })
    assert checkout.status_code == 200, checkout.text
    order = sql("""select id::text as id, partner_id::text as partner_id
                   from orders where number = :n""", n=checkout.json()["orderNumber"])
    fx.track_order(order["id"], checkout.json()["orderNumber"])
    assert order["partner_id"] == partner["id"]

    assert _ledger_count(order["id"]) == 0
    assert sql("select status::text as status from leads where id = cast(:id as uuid)",
               id=lead_id)["status"] == "registered"
    assert _audit_action(order["id"], "commission.self_referral_blocked") is not None


def test_register_lead_rejects_exact_self_but_flags_ambiguous_domain(fx):
    domain = f"review-{fx.token}.test"
    partner = _partner(fx, gstin=None, contact_email=f"owner@{domain}")
    client = login(partner["email"])

    exact = client.post("/api/partner/leads", json={
        "name": "Self", "email": partner["email"], "kind": "individual",
    })
    assert exact.status_code == 400
    assert "own account" in exact.json()["detail"].lower()

    ambiguous = client.post("/api/partner/leads", json={
        "name": "Colleague", "email": f"buyer@{domain}", "kind": "organisation",
    })
    assert ambiguous.status_code == 200, ambiguous.text
    lead_id = fx.track_lead(ambiguous.json()["id"])
    customer_id = sql("select customer_id::text as id from leads where id = cast(:id as uuid)",
                      id=lead_id)["id"]
    fx.track_customer({"id": customer_id, "email": f"buyer@{domain}"})
    flagged = sql(
        """select after from audit_events
           where action = 'self_referral.lead_review' and entity = 'customer' and entity_id = :id
           order by created_at desc limit 1""",
        id=customer_id,
    )
    assert flagged is not None
    assert "corporate_domain" in flagged["after"]["signals"]


def test_referral_partner_without_gstin_can_still_participate(fx):
    partner = _partner(fx, gstin=None)
    created = login(partner["email"]).post("/api/partner/leads", json={
        "name": "GST Optional Buyer", "email": f"buyer-{fx.token}@no-gst-{fx.token}.test",
        "kind": "organisation",
    })
    assert created.status_code == 200, created.text
    fx.track_lead(created.json()["id"])
