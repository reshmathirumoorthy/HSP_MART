"""Regression tests for GET /api/admin/orders/{number} (the React admin's order detail screen)."""
import uuid

import pytest
from sqlalchemy import text

from app.db import engine
from conftest import sql


@pytest.fixture
def detail_product():
    token = uuid.uuid4().hex[:10]
    product = {
        "id": f"aod-product-{token}",
        "sku": f"AOD-{token.upper()}",
        "slug": f"aod-product-{token}",
        "name": f"AOD Detail Product {token}",
    }
    created = {"order_ids": [], "customer_ids": []}
    sql(
        """insert into products (id, sku, slug, name, division, budget_band, category_slug, price_paise, gst_rate_bps, active)
           values (:id, :sku, :slug, :name, 'corporate', 'under_500', 'stationery', 42000, 1800, true)""",
        **product,
    )
    try:
        yield {**product, "created": created}
    finally:
        order_ids = list(created["order_ids"])
        customer_ids = list(created["customer_ids"])
        if order_ids:
            sql("delete from shipments where order_id = any(cast(:ids as uuid[]))", ids=order_ids)
            sql("delete from payments where order_id = any(cast(:ids as uuid[]))", ids=order_ids)
            sql("delete from order_lines where order_id = any(cast(:ids as uuid[]))", ids=order_ids)
            sql("delete from orders where id = any(cast(:ids as uuid[]))", ids=order_ids)
        if customer_ids:
            sql("delete from customers where id = any(cast(:ids as uuid[]))", ids=customer_ids)
        sql("delete from products where id = :id and sku = :sku", id=product["id"], sku=product["sku"])


def _order(detail_product) -> tuple[str, str]:
    number = f"O-DET-{uuid.uuid4().hex[:8].upper()}"
    email = f"detail-{uuid.uuid4().hex[:8]}@hsp.test"
    c = sql(
        """insert into customers (kind, name, email, phone, dedupe_key)
           values ('individual', 'Detail Buyer', :e, '9876543210', :e) returning id""",
        e=email,
    )
    detail_product["created"]["customer_ids"].append(str(c["id"]))
    o = sql(
        """insert into orders (number, customer_id, status, subtotal_paise, gst_paise, total_paise, paid_paise)
           values (:n, :c, 'confirmed', 42000, 7560, 49560, 49560) returning id""",
        n=number,
        c=c["id"],
    )
    detail_product["created"]["order_ids"].append(str(o["id"]))
    sql(
        """insert into order_lines (order_id, product_id, quantity, unit_price_paise, gst_rate_bps)
           values (:o, :p, 1, 42000, 1800)""",
        o=o["id"],
        p=detail_product["id"],
    )
    return number, str(o["id"])


def _shipment_columns() -> set[str]:
    with engine().connect() as c:
        rows = c.execute(text("""select column_name from information_schema.columns
                                 where table_schema = current_schema() and table_name = 'shipments'""")).mappings()
        return {r["column_name"] for r in rows}


def test_order_detail_without_shipments(admin, detail_product):
    number, _ = _order(detail_product)
    r = admin.get(f"/api/admin/orders/{number}")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["order"]["number"] == number
    assert d["order"]["status"] == "confirmed"
    assert d["order"]["customer"] == "Detail Buyer"
    assert d["order"]["customerEmail"].startswith("detail-")
    assert d["order"]["customerPhone"] == "9876543210"
    assert d["lines"][0]["sku"] == detail_product["sku"]
    assert d["payments"] == []
    assert d["shipments"] == []
    for section in ("purchaseOrders", "files", "creditNotes", "recipients", "suppliers", "ranking", "audit"):
        assert section in d


def test_order_detail_with_shipment_and_payment_data(admin, detail_product):
    number, oid = _order(detail_product)
    sql(
        """insert into payments (order_id, provider_order_id, amount_paise, status)
           values (:o, :p, 49560, 'captured')""",
        o=oid,
        p=f"detail_{number}",
    )
    present = _shipment_columns()
    cols = ["order_id", "courier", "tracking_number", "city", "dispatched_at", "delivered_at", "delivery_proof_url"]
    values: dict[str, str] = {
        "order_id": oid,
        "courier": "Delhivery",
        "tracking_number": "DET-TRK-1",
        "city": "Pune",
        "delivery_proof_url": "file:pod-1",
    }
    if "provider" in present:
        cols.append("provider")
        values["provider"] = "shiprocket"
    if "tracking_status" in present:
        cols.append("tracking_status")
        values["tracking_status"] = "delivered"
    placeholders = ["now()" if c in ("dispatched_at", "delivered_at") else f":{c}" for c in cols]
    sql(f"insert into shipments ({', '.join(cols)}) values ({', '.join(placeholders)})", **values)

    r = admin.get(f"/api/admin/orders/{number}")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["payments"][0]["providerOrderId"] == f"detail_{number}"
    assert len(d["shipments"]) == 1
    sh = d["shipments"][0]
    assert sh["courier"] == "Delhivery"
    assert sh["trackingNumber"] == "DET-TRK-1"
    assert sh["city"] == "Pune"
    assert sh["deliveryProofUrl"] == "file:pod-1"
    assert sh["provider"] == ("shiprocket" if "provider" in present else None)
    assert sh["trackingStatus"] == ("delivered" if "tracking_status" in present else None)
