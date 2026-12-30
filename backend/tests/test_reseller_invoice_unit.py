"""Isolated zero-DB unit tests for Phase A + Phase B reseller invoicing.

Covers:
- Production demo-mode fail-safe (7-row matrix)
- Buyer GSTIN & buyer state code validation (6-row matrix + normalization)
- Multi-item & zero-taxable line financial calculations & reconciliation
- Server-generated PDF content, multi-page demo watermark, safe filenames, cache headers
- Authorization & cross-partner IDOR enforcement on /api/partner/invoices/{id}/pdf

Opens NO PostgreSQL connection and writes NO rows to any database.
"""
from __future__ import annotations

import io
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.auth import CurrentUser, current_user
from app.db import get_conn
from app.errors import CommerceError
from app.main import app
from app.services import reseller_invoice_pdf as pdf_svc
from app.services import reseller_invoices as svc


class InMemoryStore:
    def __init__(self):
        self.partners_by_user: dict[str, dict] = {}
        self.invoices: dict[str, dict] = {}
        self.items: list[dict] = []

    def add_partner(
        self,
        user_id: str,
        *,
        ptype: str = "reseller",
        status: str = "active",
        gstin: str | None = "27ABCDE1234F1Z5",
        gstin_status: str = "verified",
    ) -> dict:
        rec = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "type": ptype,
            "status": status,
            "gstin": gstin,
            "gstin_verification_status": gstin_status,
        }
        self.partners_by_user[user_id] = rec
        return rec


@pytest.fixture()
def mem_env(monkeypatch):
    store = InMemoryStore()

    def fake_partner_for_user(_conn, user_id):
        return store.partners_by_user.get(str(user_id))

    def fake_one(_conn, query: str, **params):
        q = " ".join(query.lower().split())
        if q.startswith("insert into reseller_invoices"):
            iid = str(uuid.uuid4())
            rec = {
                "id": iid,
                "number": params["n"],
                "reseller_partner_id": str(params["pid"]),
                "created_by_user_id": str(params["uid"]),
                "buyer_name": params["bn"],
                "buyer_email": params["be"],
                "buyer_phone": params["bp"],
                "buyer_address": params["ba"],
                "buyer_gstin": params["bg"],
                "buyer_state_code": params["bsc"],
                "place_of_supply_state_code": params["posc"],
                "place_of_supply_name": params["posn"],
                "seller_name": params["sn"],
                "seller_address": params["sa"],
                "seller_gstin": params["sg"],
                "seller_state_code": params["ssc"],
                "is_demo": True,
                "demo_watermark": params["wm"],
                "tax_mode": params["tm"],
                "issue_date": params["idate"],
                "currency": "INR",
                "notes": params["notes"],
                "taxable_value_paise": params["taxable"],
                "discount_paise": params["discount"],
                "cgst_paise": params["cgst"],
                "sgst_paise": params["sgst"],
                "igst_paise": params["igst"],
                "reverse_charge": params["rc"],
                "subtotal_paise": params["sub"],
                "tax_paise": params["tax"],
                "total_paise": params["total"],
                "status": "issued",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            store.invoices[iid] = rec
            return {
                "id": iid,
                "number": rec["number"],
                "status": rec["status"],
                "issueDate": rec["issue_date"],
                "totalPaise": rec["total_paise"],
            }
        if "from reseller_invoices" in q and "where id =" in q:
            rec = store.invoices.get(str(params["id"]))
            if not rec or rec["reseller_partner_id"] != str(params["pid"]):
                return None
            return {
                "id": rec["id"],
                "number": rec["number"],
                "issueDate": rec["issue_date"],
                "status": rec["status"],
                "buyerName": rec["buyer_name"],
                "buyerEmail": rec["buyer_email"],
                "buyerPhone": rec["buyer_phone"],
                "buyerAddress": rec["buyer_address"],
                "buyerGstin": rec["buyer_gstin"],
                "buyerStateCode": rec["buyer_state_code"],
                "placeOfSupplyStateCode": rec["place_of_supply_state_code"],
                "placeOfSupplyName": rec["place_of_supply_name"],
                "sellerName": rec["seller_name"],
                "sellerAddress": rec["seller_address"],
                "sellerGstin": rec["seller_gstin"],
                "sellerStateCode": rec["seller_state_code"],
                "isDemo": rec["is_demo"],
                "demoWatermark": rec["demo_watermark"],
                "taxMode": rec["tax_mode"],
                "notes": rec["notes"],
                "currency": rec["currency"],
                "taxableValuePaise": rec["taxable_value_paise"],
                "discountPaise": rec["discount_paise"],
                "cgstPaise": rec["cgst_paise"],
                "sgstPaise": rec["sgst_paise"],
                "igstPaise": rec["igst_paise"],
                "reverseCharge": rec["reverse_charge"],
                "subtotalPaise": rec["subtotal_paise"],
                "taxPaise": rec["tax_paise"],
                "totalPaise": rec["total_paise"],
                "createdAt": rec["created_at"],
            }
        raise AssertionError(f"Unexpected one() SQL: {q}")

    def fake_all(_conn, query: str, **params):
        q = " ".join(query.lower().split())
        if "from reseller_invoices" in q:
            pid = str(params["pid"])
            rows = [r for r in store.invoices.values() if r["reseller_partner_id"] == pid]
            rows.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
            return [
                {
                    "id": r["id"],
                    "number": r["number"],
                    "issueDate": r["issue_date"],
                    "status": r["status"],
                    "buyerName": r["buyer_name"],
                    "buyerEmail": r["buyer_email"],
                    "buyerPhone": r["buyer_phone"],
                    "subtotalPaise": r["subtotal_paise"],
                    "discountPaise": r["discount_paise"],
                    "taxableValuePaise": r["taxable_value_paise"],
                    "taxPaise": r["tax_paise"],
                    "totalPaise": r["total_paise"],
                    "currency": r["currency"],
                    "createdAt": r["created_at"],
                    "isDemo": r["is_demo"],
                    "demoWatermark": r["demo_watermark"],
                    "taxMode": r["tax_mode"],
                }
                for r in rows
            ]
        if "from reseller_invoice_items" in q:
            iid = str(params["id"])
            return [
                {
                    "id": it["id"],
                    "description": it["description"],
                    "hsnSac": it["hsn_sac"],
                    "uom": it["uom"],
                    "quantity": it["quantity"],
                    "unitPricePaise": it["unit_price_paise"],
                    "discountPaise": it["discount_paise"],
                    "taxableValuePaise": it["taxable_value_paise"],
                    "taxRateBps": it["tax_rate_bps"],
                    "cgstPaise": it["cgst_paise"],
                    "sgstPaise": it["sgst_paise"],
                    "igstPaise": it["igst_paise"],
                    "lineSubtotalPaise": it["line_subtotal_paise"],
                    "lineTaxPaise": it["line_tax_paise"],
                    "lineTotalPaise": it["line_total_paise"],
                }
                for it in store.items
                if it["invoice_id"] == iid
            ]
        raise AssertionError(f"Unexpected all_() SQL: {q}")

    def fake_run(_conn, query: str, **params):
        q = " ".join(query.lower().split())
        if q.startswith("insert into reseller_invoice_items"):
            store.items.append(
                {
                    "id": str(uuid.uuid4()),
                    "invoice_id": str(params["iid"]),
                    "description": params["d"],
                    "hsn_sac": params["hsn"],
                    "uom": params["uom"],
                    "quantity": params["q"],
                    "unit_price_paise": params["u"],
                    "discount_paise": params["disc"],
                    "taxable_value_paise": params["taxable"],
                    "tax_rate_bps": params["r"],
                    "cgst_paise": params["cgst"],
                    "sgst_paise": params["sgst"],
                    "igst_paise": params["igst"],
                    "line_subtotal_paise": params["ls"],
                    "line_tax_paise": params["lt"],
                    "line_total_paise": params["ltt"],
                }
            )
            return
        raise AssertionError(f"Unexpected run() SQL: {q}")

    monkeypatch.setattr(svc, "partner_for_user", fake_partner_for_user)
    monkeypatch.setattr(svc, "one", fake_one)
    monkeypatch.setattr(svc, "all_", fake_all)
    monkeypatch.setattr(svc, "run", fake_run)
    monkeypatch.setattr(svc, "settings", lambda: SimpleNamespace(production=False))

    return store


def _mk_user(role: str) -> CurrentUser:
    return CurrentUser(
        id=str(uuid.uuid4()),
        session_id=str(uuid.uuid4()),
        email=f"unit-{role}@example.test",
        phone=None,
        name=f"Unit {role}",
        role=role,
        locale="en",
    )


def _payload(**overrides) -> dict:
    p = {
        "buyerName": "Synthetic Buyer Pvt Ltd",
        "buyerEmail": "buyer@example.test",
        "buyerPhone": "9998887776",
        "buyerAddress": "10 Demo Street, Pune, MH 411001",
        "buyerGstin": "",
        "buyerStateCode": "27",
        "placeOfSupplyStateCode": "27",
        "placeOfSupplyName": "Maharashtra",
        "issueDate": "2026-04-01",
        "notes": "Demo unit test",
        "reverseCharge": False,
        "items": [
            {
                "description": "Demo Gift Box",
                "hsnSac": "DEMO-HSN-0000",
                "uom": "NOS",
                "quantity": 2,
                "unitPricePaise": 10000,
                "discountPaise": 0,
                "taxRateBps": 1800,
            }
        ],
    }
    p.update(overrides)
    return p


# ── 1. Production Demo-Mode Fail-Safe (7-row matrix) ──

@pytest.mark.parametrize(
    "is_production, env_val, expected_enabled",
    [
        (False, None, False),
        (False, "0", False),
        (False, "true", False),
        (False, "yes", False),
        (False, "1", True),
        (True, "1", False),
        (True, None, False),
    ],
)
def test_demo_mode_enabled_matrix(monkeypatch, is_production, env_val, expected_enabled):
    monkeypatch.setattr(svc, "settings", lambda: SimpleNamespace(production=is_production))
    if env_val is None:
        monkeypatch.delenv("RESELLER_INVOICE_DEMO_MODE", raising=False)
    else:
        monkeypatch.setenv("RESELLER_INVOICE_DEMO_MODE", env_val)
    assert svc._demo_mode_enabled() is expected_enabled


def test_production_blocks_invoice_creation_even_with_demo_env_1(mem_env, monkeypatch):
    monkeypatch.setattr(svc, "settings", lambda: SimpleNamespace(production=True))
    monkeypatch.setenv("RESELLER_INVOICE_DEMO_MODE", "1")
    user = _mk_user("reseller")
    mem_env.add_partner(user.id)
    with pytest.raises(CommerceError, match="disabled"):
        svc.create_reseller_invoice(None, user, _payload())


# ── 2. GSTIN and Buyer State Validation (6-row matrix + normalization) ──

@pytest.mark.parametrize(
    "gstin, buyer_state, should_accept",
    [
        ("33ABCDE1234F1Z5", "33", True),
        ("29ABCDE1234F1Z5", "29", True),
        ("29ABCDE1234F1Z5", "33", False),
        ("00ABCDE1234F1Z5", "00", False),
        ("39ABCDE1234F1Z5", "39", False),
        ("", "33", True),
        ("  33abcde1234f1z5  ", "33", True),
        ("07ABCDE1234F1Z5", "7", True),
    ],
)
def test_buyer_gstin_and_state_validation_matrix(mem_env, monkeypatch, gstin, buyer_state, should_accept):
    monkeypatch.setenv("RESELLER_INVOICE_DEMO_MODE", "1")
    user = _mk_user("reseller")
    mem_env.add_partner(user.id)
    payload = _payload(buyerGstin=gstin, buyerStateCode=buyer_state, placeOfSupplyStateCode=buyer_state)
    if should_accept:
        inv = svc.create_reseller_invoice(None, user, payload)
        detail = svc.get_reseller_invoice(None, user, inv["id"])["invoice"]
        if gstin.strip():
            assert detail["buyerGstin"] == gstin.strip().upper()
            assert detail["buyerGstin"][:2] == detail["buyerStateCode"]
        else:
            assert detail["buyerGstin"] is None
    else:
        with pytest.raises(CommerceError):
            svc.create_reseller_invoice(None, user, payload)


# ── 3. Multi-Item, Discount, and Zero-Taxable Line Financial Reconciliation ──

def test_multi_item_and_zero_taxable_line_reconciliation(mem_env, monkeypatch):
    monkeypatch.setenv("RESELLER_INVOICE_DEMO_MODE", "1")
    user = _mk_user("reseller")
    mem_env.add_partner(user.id)

    inv = svc.create_reseller_invoice(
        None,
        user,
        _payload(
            items=[
                # Fully discounted line -> taxableValuePaise == 0
                {"description": "Promo Sample", "hsnSac": "DEMO-HSN-0000", "uom": "NOS", "quantity": 1, "unitPricePaise": 5000, "discountPaise": 5000, "taxRateBps": 1800},
                {"description": "Gift Hamper A", "hsnSac": "DEMO-HSN-0000", "uom": "BOX", "quantity": 2, "unitPricePaise": 10000, "discountPaise": 2000, "taxRateBps": 1800},
                {"description": "Branding Service", "hsnSac": "DEMO-SAC-0000", "uom": "SRV", "quantity": 1, "unitPricePaise": 8000, "discountPaise": 500, "taxRateBps": 1200},
            ]
        ),
    )
    detail = svc.get_reseller_invoice(None, user, inv["id"])
    head, items = detail["invoice"], detail["items"]

    assert items[0]["taxableValuePaise"] == 0
    assert items[0]["lineSubtotalPaise"] == 5000
    assert items[0]["discountPaise"] == 5000
    assert items[0]["lineTaxPaise"] == 0
    assert items[0]["lineTotalPaise"] == 0

    assert head["subtotalPaise"] == sum(i["lineSubtotalPaise"] for i in items) == 33000
    assert head["discountPaise"] == sum(i["discountPaise"] for i in items) == 7500
    assert head["taxableValuePaise"] == sum(i["taxableValuePaise"] for i in items) == 25500
    assert head["taxPaise"] == head["cgstPaise"] + head["sgstPaise"] + head["igstPaise"] == 4140
    assert head["totalPaise"] == head["taxableValuePaise"] + head["taxPaise"] == 29640


# ── 4. PDF Generation, Multi-Page Demo Watermark, Filename Safety, Authorization & IDOR ──

def test_safe_pdf_filename_prevents_traversal_and_header_injection():
    assert pdf_svc.safe_pdf_filename("HSP-RINV-DEMO-2026-ABCD1234") == "reseller-invoice-HSP-RINV-DEMO-2026-ABCD1234.pdf"
    bad = pdf_svc.safe_pdf_filename('../../evil\r\nSet-Cookie: a=b; "quote".pdf')
    assert "/" not in bad and "\\" not in bad and "\r" not in bad and "\n" not in bad and '"' not in bad
    assert bad.endswith(".pdf")
    assert pdf_svc.safe_pdf_filename("///") == "reseller-invoice-invoice.pdf"


def test_multipage_pdf_has_demo_watermark_on_every_page_and_zero_taxable_rendered(mem_env, monkeypatch):
    monkeypatch.setenv("RESELLER_INVOICE_DEMO_MODE", "1")
    user = _mk_user("reseller")
    mem_env.add_partner(user.id)

    many_items = [
        {
            "description": "Free Promo Line (100% Discount)",
            "hsnSac": "DEMO-HSN-0000",
            "uom": "NOS",
            "quantity": 1,
            "unitPricePaise": 5000,
            "discountPaise": 5000,
            "taxRateBps": 1800,
        }
    ] + [
        {
            "description": f"Corporate Hamper Line Item #{i}",
            "hsnSac": "DEMO-HSN-0000" if i % 2 == 0 else "DEMO-SAC-0000",
            "uom": "BOX",
            "quantity": 2,
            "unitPricePaise": 12500,
            "discountPaise": 500,
            "taxRateBps": 1800,
        }
        for i in range(1, 36)
    ]

    inv = svc.create_reseller_invoice(
        None,
        user,
        _payload(
            buyerGstin="27ABCDE1234F1Z5",
            buyerStateCode="27",
            placeOfSupplyStateCode="27",
            placeOfSupplyName="Maharashtra",
            reverseCharge=True,
            items=many_items,
        ),
    )
    detail = svc.get_reseller_invoice(None, user, inv["id"])
    pdf_bytes = pdf_svc.render_reseller_invoice_pdf(detail["invoice"], detail["items"])

    assert pdf_bytes.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) >= 2, f"Expected multi-page PDF, got {len(reader.pages)} page(s)"

    full_text = []
    for page_idx, page in enumerate(reader.pages):
        txt = page.extract_text() or ""
        full_text.append(txt)
        assert "DEMO - NOT A TAX INVOICE" in txt, f"Missing demo watermark on page {page_idx + 1}"

    combined = "\n".join(full_text)
    assert detail["invoice"]["number"] in combined
    assert "27ABCDE1234F1Z5" in combined
    assert "Maharashtra" in combined
    assert "Total Discount" in combined
    assert "Rs. 0.00" in combined
    assert "Reverse Charge" in combined


def test_pdf_endpoint_authorization_idor_and_headers(mem_env, monkeypatch):
    monkeypatch.setenv("RESELLER_INVOICE_DEMO_MODE", "1")
    owner = _mk_user("reseller")
    other_reseller = _mk_user("reseller")
    pending_reseller = _mk_user("reseller")
    unverified_reseller = _mk_user("reseller")
    associate = _mk_user("associate")
    franchise = _mk_user("franchise")

    mem_env.add_partner(owner.id, ptype="reseller", status="active", gstin_status="verified")
    mem_env.add_partner(other_reseller.id, ptype="reseller", status="active", gstin_status="verified")
    mem_env.add_partner(pending_reseller.id, ptype="reseller", status="kyc_pending", gstin_status="verified")
    mem_env.add_partner(unverified_reseller.id, ptype="reseller", status="active", gstin_status="pending_verification")
    mem_env.add_partner(associate.id, ptype="associate", status="active", gstin=None, gstin_status="not_required")
    mem_env.add_partner(franchise.id, ptype="franchise", status="active", gstin=None, gstin_status="not_required")

    created = svc.create_reseller_invoice(None, owner, _payload())
    inv_id = created["id"]

    active_user = {"u": None}
    app.dependency_overrides[current_user] = lambda: active_user["u"]
    app.dependency_overrides[get_conn] = lambda: (yield None)

    try:
        client = TestClient(app)

        # Unauthenticated -> 401
        active_user["u"] = None
        assert client.get(f"/api/partner/invoices/{inv_id}/pdf").status_code == 401

        # Non-reseller roles -> 403
        for u in (_mk_user("customer"), _mk_user("supplier"), _mk_user("hsp_admin"), _mk_user("hsp_finance"), associate, franchise):
            active_user["u"] = u
            assert client.get(f"/api/partner/invoices/{inv_id}/pdf").status_code == 403

        # Inactive or unverified reseller -> 403
        for u in (pending_reseller, unverified_reseller):
            active_user["u"] = u
            assert client.get(f"/api/partner/invoices/{inv_id}/pdf").status_code == 403

        # Cross-partner IDOR -> 404 (identical to missing/invalid UUID, no existence leak)
        active_user["u"] = other_reseller
        r_idor = client.get(f"/api/partner/invoices/{inv_id}/pdf")
        r_missing = client.get(f"/api/partner/invoices/{uuid.uuid4()}/pdf")
        r_bad_uuid = client.get("/api/partner/invoices/not-a-uuid/pdf")
        assert r_idor.status_code == 404
        assert r_missing.status_code == 404
        assert r_bad_uuid.status_code == 404
        assert r_idor.json() == r_missing.json() == r_bad_uuid.json()

        # Authorized owner -> 200 PDF with strict private cache headers & safe filename
        active_user["u"] = owner
        r_ok = client.get(f"/api/partner/invoices/{inv_id}/pdf")
        assert r_ok.status_code == 200
        assert r_ok.headers["content-type"].startswith("application/pdf")
        assert "attachment;" in r_ok.headers["content-disposition"]
        assert f'filename="{pdf_svc.safe_pdf_filename(created["number"])}"' in r_ok.headers["content-disposition"]
        assert "private" in r_ok.headers["cache-control"]
        assert "no-store" in r_ok.headers["cache-control"]
        assert r_ok.headers.get("x-content-type-options") == "nosniff"
        assert r_ok.content.startswith(b"%PDF-")
        reader = PdfReader(io.BytesIO(r_ok.content))
        assert "DEMO - NOT A TAX INVOICE" in (reader.pages[0].extract_text() or "")
    finally:
        app.dependency_overrides.clear()
