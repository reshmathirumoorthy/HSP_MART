import logging
import uuid

from conftest import login, make_user, sql

from app.services import grievances


def _order(email: str, category: str) -> tuple[str, str]:
    number = f"O-GL-{uuid.uuid4().hex[:8].upper()}"
    customer = sql(
        """insert into customers (kind, name, email, dedupe_key)
           values ('individual', 'List Buyer', :e, :e) returning id""",
        e=email,
    )
    order = sql(
        """insert into orders (number, customer_id, status, subtotal_paise, gst_paise, total_paise, paid_paise)
           values (:n, :c, 'dispatched', 42000, 7560, 49560, 49560) returning id""",
        n=number,
        c=customer["id"],
    )
    sql(
        """insert into order_lines (order_id, product_id, quantity, unit_price_paise, gst_rate_bps)
           values (:o, 'executive-notebook-01', 1, 42000, 1800)""",
        o=order["id"],
    )
    user = login(email)
    response = user.post(
        f"/api/my/orders/{number}/grievances",
        json={"category": category, "description": f"Customer reported a {category.replace('_', ' ')} problem"},
    )
    assert response.status_code == 200, response.text
    return number, response.json()["number"]


def _supplier_with_po(admin, order_number: str) -> str:
    email = make_user("supplier")
    supplier = admin.post(
        "/api/admin/suppliers",
        json={"name": f"List Supplier {uuid.uuid4().hex[:6]}", "city": "Pune", "loginEmail": email},
    ).json()
    sql(
        """insert into purchase_orders (number, order_id, supplier_id, total_cost_paise)
           select :pn, id, cast(:s as uuid), 30000 from orders where number = :n""",
        pn=f"PO-GL-{uuid.uuid4().hex[:6]}",
        s=supplier["id"],
        n=order_number,
    )
    return supplier["id"]


def test_complaints_schema_is_available_to_admin_list():
    names = sql(
        """select string_agg(column_name, ',') as names
           from information_schema.columns
           where table_schema = 'public' and table_name = 'grievances'"""
    )["names"]
    columns = names.split(",") if names else []
    assert {
        "id", "number", "order_id", "raised_by", "raised_by_role", "category", "description",
        "status", "supplier_id", "supplier_note", "resolution", "credit_note_id",
        "due_at", "resolved_at", "created_at",
    } <= set(columns)


def test_missing_complaints_schema_logs_clear_error(admin, monkeypatch, caplog):
    real_one = grievances.one

    def fake_one(conn, query, **params):
        if "to_regclass('public.grievances')" in query:
            return {"ok": False}
        return real_one(conn, query, **params)

    monkeypatch.setattr(grievances, "one", fake_one)
    with caplog.at_level(logging.ERROR, logger="hsp.grievances"):
        response = admin.get("/api/admin/grievances?status=active")

    assert response.status_code == 503
    assert "database is not fully set up" in response.json()["detail"]
    assert "public.grievances not found" in caplog.text
    assert "to_regclass" not in response.text


def test_admin_grievance_list_requires_staff(anon):
    response = anon.get("/api/admin/grievances?status=active")
    assert response.status_code == 401

    customer = login(make_user("customer"))
    response = customer.get("/api/admin/grievances?status=active")
    assert response.status_code == 403


def test_admin_grievance_list_does_not_hide_backend_failure(admin, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("simulated grievance query failure")

    monkeypatch.setattr(grievances, "for_admin", boom)
    response = admin.get("/api/admin/grievances?status=active")
    assert response.status_code == 500
    assert response.json()["detail"] == "Something went wrong. Please try again."


def test_admin_grievance_list_filters_and_response_shape(admin):
    email = make_user("customer")
    open_order, open_number = _order(email, "damaged")
    supplier_order, supplier_number = _order(email, "missing")
    resolved_order, resolved_number = _order(email, "wrong_item")
    closed_order, closed_number = _order(email, "quality")

    supplier_id = _supplier_with_po(admin, supplier_order)
    assert admin.post(
        f"/api/admin/grievances/{supplier_number}/assign", json={"supplierId": supplier_id}
    ).status_code == 200

    credit_note = sql(
        """insert into credit_notes
               (number, order_id, reason, lines, taxable_paise, gst_paise, total_paise,
                status, refund_paise, refund_status, created_by)
           values (:n, (select id from orders where number = :o), 'Refund for wrong item', '[]'::jsonb,
                   42000, 7560, 49560, 'approved', 49560, 'processed',
                   (select id from users where role = 'hsp_admin' limit 1))
           returning number""",
        n=f"CN-GL-{uuid.uuid4().hex[:8].upper()}",
        o=resolved_order,
    )["number"]
    assert admin.post(
        f"/api/admin/grievances/{resolved_number}/resolve",
        json={"resolution": "Replacement delivered and confirmed", "creditNote": credit_note},
    ).status_code == 200

    assert admin.post(
        f"/api/admin/grievances/{closed_number}/resolve",
        json={"resolution": "Goodwill credit processed and acknowledged"},
    ).status_code == 200
    assert admin.post(f"/api/admin/grievances/{closed_number}/close").status_code == 200

    def list_rows(query: str = "") -> list[dict]:
        response = admin.get(f"/api/admin/grievances{query}")
        assert response.status_code == 200, response.text
        body = response.json()
        assert isinstance(body, list)  # the admin page expects a bare array, not a paginated envelope
        return body

    def numbers(query: str = "") -> set[str]:
        return {row["number"] for row in list_rows(query)}

    ours = {open_number, supplier_number, resolved_number, closed_number}

    active = numbers("?status=active")
    assert {open_number, supplier_number} <= active
    assert not {resolved_number, closed_number} & active

    assert open_number in numbers("?status=open")
    assert supplier_number not in numbers("?status=open")
    assert supplier_number in numbers("?status=with_supplier")
    assert resolved_number in numbers("?status=resolved")
    assert closed_number in numbers("?status=closed")
    assert ours <= numbers()  # "All" sends no status query parameter

    rows = {row["number"]: row for row in list_rows() if row["number"] in ours}
    resolved_row = rows[resolved_number]
    expected_keys = {
        "id", "number", "category", "description", "status", "raisedByRole", "supplierNote",
        "resolution", "dueAt", "resolvedAt", "createdAt", "overdue", "orderNumber",
        "supplierName", "creditNote", "suppliers",
    }
    assert expected_keys <= set(resolved_row)
    assert resolved_row["orderNumber"] == resolved_order
    assert resolved_row["creditNote"] == credit_note
    assert resolved_row["resolution"] == "Replacement delivered and confirmed"
    assert isinstance(resolved_row["suppliers"], list)
    assert isinstance(resolved_row["overdue"], bool)
