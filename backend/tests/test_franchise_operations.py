"""Phase 4: secure franchise sales, order and commission operations (read-only views)."""
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.db import engine
from app.services import ledger as ledger_service
from app.services.ledger import latest_ledger
from conftest import login, sql


def many(q: str, **p):
    with engine().begin() as c:
        r = c.execute(text(q), p)
        return [dict(row) for row in r.mappings().all()]


def run(q: str, **p):
    with engine().begin() as c:
        c.execute(text(q), p)


@pytest.fixture
def ops_data():
    token = uuid.uuid4().hex[:10]
    emails = {k: f"p4-{k}-{token}@hsp.test" for k in ("a", "b", "admin", "finance", "procurement")}
    emails["customer_a"] = f"p4-ca-{token}@hsp.test"
    emails["customer_b"] = f"p4-cb-{token}@hsp.test"

    user_ids = {}
    for key, role in (("a", "franchise"), ("b", "franchise"), ("admin", "hsp_admin"),
                      ("finance", "hsp_finance"), ("procurement", "hsp_procurement"),
                      ("customer_a", "customer"), ("customer_b", "customer")):
        user_ids[key] = sql("insert into users (email, role) values (:e, cast(:r as role)) returning id::text as id",
                            e=emails[key], r=role)["id"]

    def partner(key, code, status="active"):
        return sql("""insert into partners (user_id, code, type, status, city, state, pan, gstin, bank_ifsc,
                                             bank_account_last4, agreement_version, agreement_accepted_at, kyc_verified_at,
                                             commission_bps, service_fee_bps)
                      values (cast(:u as uuid), :c, 'franchise', cast(:s as partner_status), 'Nagpur', 'MH',
                              'ABCDE1234F', '27ABCDE1234F1Z5', 'HDFC0001234', '1234', 'HSP-PA-2026.1', now(), now(), 1000, 200)
                      returning id::text as id""",
                   u=user_ids[key], c=code, s=status)["id"]

    partner_a = partner("a", f"P4A-{token}")
    partner_b = partner("b", f"P4B-{token}")

    def customer(key, name):
        email = emails[key]
        return sql("""insert into customers (kind, name, email, phone, dedupe_key)
                      values ('organisation', :n, :e, '9876543210', :e) returning id::text as id""",
                   n=name, e=email)["id"]

    customer_a = customer("customer_a", "P4 Buyer A")
    customer_b = customer("customer_b", "P4 Buyer B")

    def order(number, customer_id, partner_id, status, total, paid=0, credited=0, refunded=0):
        return sql("""insert into orders (number, customer_id, partner_id, status, subtotal_paise, gst_paise,
                                          total_paise, paid_paise, credited_paise, refunded_paise, delivered_at)
                      values (:n, cast(:c as uuid), cast(:p as uuid), cast(:s as order_status), :sub, :gst, :t, :paid,
                              :credited, :refunded, case when :s = 'delivered' then now() else null end)
                      returning id::text as id""",
                   n=number, c=customer_id, p=partner_id, s=status, sub=total - (total // 6),
                   gst=total // 6, t=total, paid=paid, credited=credited, refunded=refunded)["id"]

    prefix = f"P4O-{token}"
    orders = {
        "a_confirmed": order(f"{prefix}-A1", customer_a, partner_a, "confirmed", 118000, paid=118000),
        "a_delivered": order(f"{prefix}-A2", customer_a, partner_a, "delivered", 50000, paid=45000, credited=5000),
        "a_cancelled": order(f"{prefix}-A3", customer_a, partner_a, "cancelled", 70000),
        "b_confirmed": order(f"{prefix}-B1", customer_b, partner_b, "confirmed", 900000, paid=900000),
    }

    product = sql("select id from products order by id limit 1")["id"]
    for order_id in orders.values():
        run("insert into order_lines (order_id, product_id, quantity, unit_price_paise, gst_rate_bps) "
            "values (cast(:o as uuid), :p, 1, 10000, 1800)", o=order_id, p=product)

    payout = sql("""insert into payouts (partner_id, gross_paise, tds_paise, net_paise, bank_destination,
                                         idempotency_key, status, requested_by)
                    values (cast(:p as uuid), 4500, 450, 4050, 'HDFC0001234-1234', :k, 'approved', cast(:u as uuid))
                    returning id::text as id""",
                 p=partner_a, k=f"p4-payout-{token}", u=user_ids["admin"])["id"]

    def ledger(order_id, partner_id, status, amount, payout_id=None):
        return sql("""insert into commission_ledger (partner_id, order_id, rate_bps, eligible_base_paise,
                                                     amount_paise, deductions_paise, status, payout_id, note)
                      values (cast(:p as uuid), cast(:o as uuid), 1000, 100000, :a, :d, cast(:s as commission_status),
                              cast(:po as uuid), :n) returning id::text as id""",
                   p=partner_id, o=order_id, a=amount, d=500 if status == "approved" else 0, s=status,
                   po=payout_id, n=f"P4 {status}")["id"]

    ledger_ids = [
        ledger(orders["a_confirmed"], partner_a, "pending", 10000),
        ledger(orders["a_confirmed"], partner_a, "earned", 10000),
        ledger(orders["a_delivered"], partner_a, "approved", 5000, payout),
        ledger(orders["a_cancelled"], partner_a, "reversed", 7000),
        ledger(orders["b_confirmed"], partner_b, "pending", 90000),
    ]

    territory_a = sql("""insert into franchise_territories (name, state, district, city, status, partner_id)
                         values (:n, 'MH', 'Nagpur', 'Nagpur', 'active', cast(:p as uuid)) returning id::text as id""",
                      n=f"P4 Territory A {token}", p=partner_a)["id"]
    territory_b = sql("""insert into franchise_territories (name, state, district, city, status, partner_id)
                         values (:n, 'MH', 'Pune', 'Pune', 'active', cast(:p as uuid)) returning id::text as id""",
                      n=f"P4 Territory B {token}", p=partner_b)["id"]

    ctx = {
        "token": token, "emails": emails, "user_ids": user_ids, "partners": {"a": partner_a, "b": partner_b},
        "customers": {"a": customer_a, "b": customer_b}, "orders": orders, "ledger_ids": ledger_ids,
        "payout": payout, "territories": {"a": territory_a, "b": territory_b},
        "order_numbers": {k: f"{prefix}-{suffix}" for k, suffix in
                          (("a_confirmed", "A1"), ("a_delivered", "A2"), ("a_cancelled", "A3"), ("b_confirmed", "B1"))},
    }
    yield ctx

    entity_ids = list(user_ids.values()) + list(orders.values()) + ledger_ids + [payout, partner_a, partner_b,
                                                                                  territory_a, territory_b]
    with engine().begin() as c:
        c.execute(text("delete from audit_events where actor_id = any(cast(:ids as uuid[])) "
                       "or entity_id = any(cast(:eids as text[]))"),
                  {"ids": list(user_ids.values()), "eids": entity_ids})
        c.execute(text("delete from sessions where user_id = any(cast(:ids as uuid[]))"),
                  {"ids": list(user_ids.values())})
        c.execute(text("delete from otp_codes where identifier = any(cast(:emails as text[]))"),
                  {"emails": list(emails.values())})
        c.execute(text("delete from notifications where recipient = any(cast(:emails as text[]))"),
                  {"emails": list(emails.values())})
        c.execute(text("delete from commission_ledger where id = any(cast(:ids as uuid[]))"), {"ids": ledger_ids})
        c.execute(text("delete from payouts where id = cast(:id as uuid)"), {"id": payout})
        c.execute(text("delete from order_lines where order_id = any(cast(:ids as uuid[]))"),
                  {"ids": list(orders.values())})
        c.execute(text("delete from orders where id = any(cast(:ids as uuid[]))"), {"ids": list(orders.values())})
        c.execute(text("delete from customers where id = any(cast(:ids as uuid[]))"),
                  {"ids": [customer_a, customer_b]})
        c.execute(text("delete from franchise_territories where id = any(cast(:ids as uuid[]))"),
                  {"ids": [territory_a, territory_b]})
        c.execute(text("delete from partners where id = any(cast(:ids as uuid[]))"),
                  {"ids": [partner_a, partner_b]})
        c.execute(text("delete from users where id = any(cast(:ids as uuid[]))"), {"ids": list(user_ids.values())})


def test_franchise_overview_orders_and_ledger_are_own_and_derived(ops_data):
    a = login(ops_data["emails"]["a"])
    overview = a.get("/api/partner/operations/overview")
    assert overview.status_code == 200, overview.text
    data = overview.json()
    assert data["partner"]["code"] == f"P4A-{ops_data['token']}"
    assert data["metrics"]["orders"] == 3
    assert data["metrics"]["activeOrders"] == 2
    assert data["metrics"]["grossSalesPaise"] == 168000
    assert data["metrics"]["netSalesPaise"] == 163000
    assert data["metrics"]["collectedPaise"] == 163000
    assert data["metrics"]["outstandingPaise"] == 0
    assert data["metrics"]["statusCounts"]["cancelled"] == 1
    assert data["commissionTotals"] == {"pending": 0, "earned": 10000, "approved": 4500, "paid": 0, "reversed": 7000}
    assert len(data["payouts"]) == 1
    assert all(t["id"] == ops_data["territories"]["a"] for t in data["territories"])

    cancelled = a.get("/api/partner/operations/orders", params={"status": "cancelled"})
    assert cancelled.status_code == 200, cancelled.text
    assert [o["number"] for o in cancelled.json()["orders"]] == [ops_data["order_numbers"]["a_cancelled"]]

    detail = a.get(f"/api/partner/operations/orders/{ops_data['order_numbers']['a_confirmed']}")
    assert detail.status_code == 200, detail.text
    detail_data = detail.json()
    assert len(detail_data["lines"]) == 1
    assert detail_data["commission"][0]["status"] == "earned"  # latest append-only row, not the pending one
    assert detail_data["commission"][0]["amountPaise"] == 10000

    other = a.get(f"/api/partner/operations/orders/{ops_data['order_numbers']['b_confirmed']}")
    assert other.status_code == 404, other.text

    ledger = a.get("/api/partner/operations/commissions")
    assert ledger.status_code == 200, ledger.text
    ledger_data = ledger.json()
    assert len(ledger_data["rows"]) == 3  # distinct on (order_id) prevents duplicate rows
    assert {r["partnerCode"] for r in ledger_data["rows"]} == {f"P4A-{ops_data['token']}"}
    assert all(r["netPaise"] == r["amountPaise"] - r["deductionsPaise"] for r in ledger_data["rows"])

    reversed_only = a.get("/api/partner/operations/commissions", params={"status": "reversed"})
    assert reversed_only.status_code == 200, reversed_only.text
    assert reversed_only.json()["filteredTotals"]["reversed"] == 7000
    assert len(reversed_only.json()["rows"]) == 1


def test_franchise_filters_validation_and_read_only(ops_data):
    a = login(ops_data["emails"]["a"])
    base = "/api/partner/operations"

    future = (date.today() + timedelta(days=2)).isoformat()
    empty = a.get(f"{base}/orders", params={"dateFrom": future})
    assert empty.status_code == 200, empty.text
    assert empty.json()["orders"] == []

    own_territory = a.get(f"{base}/orders", params={"territoryId": ops_data["territories"]["a"]})
    assert own_territory.status_code == 200, own_territory.text
    assert len(own_territory.json()["orders"]) == 3

    other_territory = a.get(f"{base}/orders", params={"territoryId": ops_data["territories"]["b"]})
    assert other_territory.status_code == 400, other_territory.text

    search = a.get(f"{base}/orders", params={"search": ops_data["order_numbers"]["a_delivered"]})
    assert search.status_code == 200, search.text
    assert [o["number"] for o in search.json()["orders"]] == [ops_data["order_numbers"]["a_delivered"]]

    one_order = a.get(f"{base}/commissions", params={"orderNumber": ops_data["order_numbers"]["a_confirmed"]})
    assert one_order.status_code == 200, one_order.text
    rows = one_order.json()["rows"]
    assert len(rows) == 1
    assert rows[0]["status"] == "earned"
    assert rows[0]["amountPaise"] == 10000  # reported from ledger, never recalculated by the view

    assert a.get(f"{base}/orders", params={"status": "unknown"}).status_code == 400
    assert a.get(f"{base}/orders", params={"dateFrom": "27-11-2026"}).status_code == 400
    assert a.post(f"{base}/overview").status_code == 405
    assert a.post(f"{base}/orders").status_code == 405
    assert a.post(f"{base}/commissions").status_code == 405


def test_admin_finance_review_is_authorized_and_filtered(ops_data):
    anon_client = login(ops_data["emails"]["customer_a"])
    anon_client.cookies.clear()
    assert anon_client.get("/api/admin/franchise-operations/overview").status_code == 401

    franchise = login(ops_data["emails"]["a"])
    procurement = login(ops_data["emails"]["procurement"])
    assert franchise.get("/api/admin/franchise-operations/overview").status_code == 403
    assert procurement.get("/api/admin/franchise-operations/overview").status_code == 403

    finance = login(ops_data["emails"]["finance"])
    overview = finance.get("/api/admin/franchise-operations/overview",
                           params={"partnerId": ops_data["partners"]["a"]})
    assert overview.status_code == 200, overview.text
    data = overview.json()
    assert data["metrics"]["orders"] == 3
    assert len(data["partners"]) == 1
    assert data["partners"][0]["code"] == f"P4A-{ops_data['token']}"

    admin = login(ops_data["emails"]["admin"])
    delivered = admin.get("/api/admin/franchise-operations/orders",
                          params={"partnerId": ops_data["partners"]["a"], "status": "delivered"})
    assert delivered.status_code == 200, delivered.text
    assert [o["number"] for o in delivered.json()["orders"]] == [ops_data["order_numbers"]["a_delivered"]]

    commission = admin.get("/api/admin/franchise-operations/commissions",
                           params={"partnerId": ops_data["partners"]["a"], "status": "approved"})
    assert commission.status_code == 200, commission.text
    row = commission.json()["rows"][0]
    assert row["partnerCode"] == f"P4A-{ops_data['token']}"
    assert row["netPaise"] == 4500
    assert row["payoutStatus"] == "approved"

    territory_only = admin.get("/api/admin/franchise-operations/commissions",
                               params={"territoryId": ops_data["territories"]["b"]})
    assert territory_only.status_code == 200, territory_only.text
    assert all(r["partnerCode"] == f"P4B-{ops_data['token']}" for r in territory_only.json()["rows"])

    assert admin.get("/api/admin/franchise-operations/overview", params={"partnerId": "not-a-uuid"}).status_code == 400


def test_suspended_and_terminated_franchises_keep_read_only_history(ops_data):
    a = login(ops_data["emails"]["a"])
    admin = login(ops_data["emails"]["admin"])
    partner_id = ops_data["partners"]["a"]
    status_url = f"/api/admin/partners/{partner_id}/status"

    assert admin.post(status_url, json={"status": "suspended"}).status_code == 200
    suspended = a.get("/api/partner/operations/overview")
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["partner"]["status"] == "suspended"
    assert suspended.json()["metrics"]["orders"] == 3
    assert a.post("/api/partner/operations/orders").status_code == 405

    # Existing finance rules still guard payouts for a suspended/terminated franchise.
    payout = admin.post(f"/api/admin/partners/{partner_id}/payouts")
    assert payout.status_code == 400, payout.text
    assert "active" in payout.json()["detail"]

    run("update partners set status = 'terminated' where id = cast(:id as uuid)", id=partner_id)
    terminated = a.get("/api/partner/operations/commissions")
    assert terminated.status_code == 200, terminated.text
    assert terminated.json()["partner"]["status"] == "terminated"
    assert len(terminated.json()["rows"]) == 3


def test_latest_ledger_filtering_with_real_sql(ops_data):
    orders = ops_data["orders"]
    partners = ops_data["partners"]
    fixture_order_ids = set(orders.values())
    expected_latest = {
        orders["a_confirmed"]: ("earned", 10000),
        orders["a_delivered"]: ("approved", 5000),
        orders["a_cancelled"]: ("reversed", 7000),
        orders["b_confirmed"]: ("pending", 90000),
    }
    partner_a_orders = {orders["a_confirmed"], orders["a_delivered"], orders["a_cancelled"]}

    with engine().connect() as conn:
        rows = latest_ledger(conn, order_id=orders["a_confirmed"])
        assert [r["order_id"] for r in rows] == [orders["a_confirmed"]]
        assert (rows[0]["status"], rows[0]["amount_paise"]) == expected_latest[orders["a_confirmed"]]

        rows = latest_ledger(conn, partner_id=partners["a"])
        assert len(rows) == 3
        assert {r["order_id"] for r in rows} == partner_a_orders
        assert all(r["partner_id"] == partners["a"] for r in rows)
        assert {r["order_id"]: (r["status"], r["amount_paise"]) for r in rows} == {
            order_id: expected_latest[order_id] for order_id in partner_a_orders
        }

        rows = latest_ledger(conn, order_ids=[orders["a_confirmed"], orders["a_delivered"]])
        assert len(rows) == 2
        assert {r["order_id"] for r in rows} == {orders["a_confirmed"], orders["a_delivered"]}
        assert {r["order_id"]: (r["status"], r["amount_paise"]) for r in rows} == {
            orders["a_confirmed"]: expected_latest[orders["a_confirmed"]],
            orders["a_delivered"]: expected_latest[orders["a_delivered"]],
        }

        rows = latest_ledger(conn, partner_ids=[partners["a"], partners["b"]])
        assert len(rows) == 4
        assert {r["order_id"] for r in rows} == fixture_order_ids
        assert {r["partner_id"] for r in rows} == {partners["a"], partners["b"]}
        assert {r["order_id"]: (r["status"], r["amount_paise"]) for r in rows} == expected_latest

        rows = latest_ledger(
            conn,
            order_ids=[orders["a_confirmed"], orders["b_confirmed"]],
            partner_ids=[partners["a"]],
        )
        assert [r["order_id"] for r in rows] == [orders["a_confirmed"]]
        assert rows[0]["partner_id"] == partners["a"]

        rows = latest_ledger(
            conn,
            order_ids=[orders["a_confirmed"], orders["b_confirmed"]],
            partner_ids=[partners["b"]],
        )
        assert [r["order_id"] for r in rows] == [orders["b_confirmed"]]
        assert rows[0]["partner_id"] == partners["b"]

        rows = latest_ledger(conn, order_id=orders["a_delivered"], partner_id=partners["a"])
        assert [r["order_id"] for r in rows] == [orders["a_delivered"]]
        assert (rows[0]["status"], rows[0]["amount_paise"]) == expected_latest[orders["a_delivered"]]
        assert latest_ledger(conn, order_id=orders["b_confirmed"], partner_id=partners["a"]) == []

        assert latest_ledger(
            conn,
            order_id=orders["a_confirmed"],
            order_ids=[orders["b_confirmed"]],
        ) == []
        assert latest_ledger(
            conn,
            partner_id=partners["a"],
            partner_ids=[partners["b"]],
        ) == []

        rows = latest_ledger(
            conn,
            order_id=orders["a_confirmed"],
            order_ids=[orders["a_confirmed"], orders["b_confirmed"]],
            partner_id=partners["a"],
            partner_ids=[partners["a"], partners["b"]],
        )
        assert [r["order_id"] for r in rows] == [orders["a_confirmed"]]
        assert latest_ledger(
            conn,
            order_id=orders["a_confirmed"],
            order_ids=[orders["a_confirmed"], orders["b_confirmed"]],
            partner_id=partners["b"],
            partner_ids=[partners["a"], partners["b"]],
        ) == []

        rows = latest_ledger(conn)
        fixture_rows = {r["order_id"]: r for r in rows if r["order_id"] in fixture_order_ids}
        assert set(fixture_rows) == fixture_order_ids
        assert {order_id: (row["status"], row["amount_paise"]) for order_id, row in fixture_rows.items()} == expected_latest


def test_latest_ledger_empty_filters_short_circuit(ops_data, monkeypatch):
    calls = []

    def forbidden_all_(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("latest_ledger queried the database despite an empty batch filter")

    monkeypatch.setattr(ledger_service, "all_", forbidden_all_)

    with engine().connect() as conn:
        assert latest_ledger(conn, order_ids=[]) == []
        assert latest_ledger(conn, partner_ids=[]) == []
        assert latest_ledger(conn, order_ids=[], partner_ids=[]) == []
        assert latest_ledger(conn, order_id=ops_data["orders"]["a_confirmed"], order_ids=[]) == []
        assert latest_ledger(conn, partner_id=ops_data["partners"]["a"], partner_ids=[]) == []

    assert calls == []
