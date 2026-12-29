"""Phase 2 Feature 1: franchise territory management."""
import uuid

from conftest import login, make_user, sql


def _partner(*, status: str = "active", kind: str = "franchise", kyc: bool = True):
    role = "franchise" if status == "active" and kind == "franchise" else "customer"
    email = make_user(role)
    user = sql("select id::text as id from users where email = :e", e=email)
    token = uuid.uuid4().hex[:8]
    partner = sql(
        f"""insert into partners (user_id, code, type, status, city, state, pan, gstin, bank_ifsc,
                                  bank_account_last4, agreement_version, agreement_accepted_at, kyc_verified_at)
            values (cast(:u as uuid), :c, cast(:t as partner_type), cast(:s as partner_status), 'Nagpur', 'MH',
                    'ABCDE1234F', '27ABCDE1234F1Z5', 'HDFC0001234', '1234', 'HSP-PA-2026.1', now(),
                    {'now()' if kyc else 'null'})
            returning id::text as id""",
        u=user["id"], c=f"HSP-{'F' if kind == 'franchise' else 'A'}-{token}",
        t=kind, s=status,
    )
    return email, partner["id"]


def _payload(*, city=None, district=None, name=None, state="MH"):
    suffix = uuid.uuid4().hex[:8]
    return {
        "name": name or f"North Hub {suffix}",
        "state": state,
        "district": district or f"Central {suffix}",
        "city": city or f"Nagpur {suffix}",
    }


def _create(admin, **kwargs):
    payload = _payload(**kwargs)
    r = admin.post("/api/admin/franchise/territories", json=payload)
    assert r.status_code == 200, r.text
    return payload, r.json()["territory"]["id"]


def test_create_validates_and_rejects_duplicate_identity(admin):
    payload, territory_id = _create(admin)
    assert territory_id

    row = sql("select * from franchise_territories where id = cast(:id as uuid)", id=territory_id)
    assert row["name"] == payload["name"]
    assert row["status"] == "inactive"
    assert row["partner_id"] is None
    assert row["created_at"] and row["updated_at"]

    duplicate = admin.post("/api/admin/franchise/territories", json={
        **payload, "name": payload["name"].upper(), "city": payload["city"].upper()})
    assert duplicate.status_code == 400
    assert "already exists" in duplicate.json()["detail"]

    blank = admin.post("/api/admin/franchise/territories", json={**payload, "name": "   "})
    assert blank.status_code == 400
    too_long = admin.post("/api/admin/franchise/territories", json={**payload, "name": "x" * 200})
    assert too_long.status_code == 422

    audit = sql("select count(*)::int as n from audit_events where action = 'territory.created'")
    assert audit["n"] >= 1


def test_edit_territory_details_and_missing_territory(admin):
    _, territory_id = _create(admin)
    suffix = uuid.uuid4().hex[:8]
    updated = {"name": f"Renamed Hub {suffix}", "state": "MH", "district": f"Renamed District {suffix}", "city": f"Renamed City {suffix}"}
    r = admin.post(f"/api/admin/franchise/territories/{territory_id}/edit", json=updated)
    assert r.status_code == 200, r.text
    assert r.json()["territory"]["name"] == updated["name"]

    missing = str(uuid.uuid4())
    assert admin.get(f"/api/admin/franchise/territories/{missing}").status_code == 404
    assert admin.post(f"/api/admin/franchise/territories/{missing}/edit", json=updated).status_code == 404

    _, other_id = _create(admin)
    clash = admin.post(f"/api/admin/franchise/territories/{other_id}/edit", json=updated)
    assert clash.status_code == 400


def test_assignment_requires_an_approved_active_franchise(admin):
    _, territory_id = _create(admin)
    _, approved = _partner(status="active")
    _, pending = _partner(status="kyc_pending", kyc=False)
    _, rejected = _partner(status="rejected", kyc=False)
    _, suspended = _partner(status="suspended")
    _, terminated = _partner(status="terminated")
    _, associate = _partner(status="active", kind="associate")

    for partner_id in (pending, rejected, suspended, terminated, associate, str(uuid.uuid4()), "not-a-uuid"):
        r = admin.post(f"/api/admin/franchise/territories/{territory_id}/assign", json={"partnerId": partner_id})
        assert r.status_code == 400, (partner_id, r.text)
        row = sql("select partner_id from franchise_territories where id = cast(:id as uuid)", id=territory_id)
        assert row["partner_id"] is None

    r = admin.post(f"/api/admin/franchise/territories/{territory_id}/assign", json={"partnerId": approved})
    assert r.status_code == 200, r.text
    assert r.json()["territory"]["partnerCode"]

    unassign = admin.post(f"/api/admin/franchise/territories/{territory_id}/assign", json={"partnerId": None})
    assert unassign.status_code == 200, unassign.text
    assert unassign.json()["territory"]["partnerId"] is None


def test_reassign_moves_territory_and_is_scoped_to_each_franchise(admin):
    email_a, partner_a = _partner()
    email_b, partner_b = _partner()
    a, b = login(email_a), login(email_b)
    _, first = _create(admin)
    _, second = _create(admin)

    assert admin.post(f"/api/admin/franchise/territories/{first}/assign", json={"partnerId": partner_a}).status_code == 200
    assert admin.post(f"/api/admin/franchise/territories/{second}/assign", json={"partnerId": partner_b}).status_code == 200

    own_a = a.get("/api/partner/territories")
    own_b = b.get("/api/partner/territories")
    assert own_a.status_code == 200 and own_b.status_code == 200, (own_a.text, own_b.text)
    assert [t["id"] for t in own_a.json()["territories"]] == [first]
    assert [t["id"] for t in own_b.json()["territories"]] == [second]
    assert "partnerCode" not in own_a.json()["territories"][0]
    assert "pan" not in own_a.text.lower()

    reassign = admin.post(f"/api/admin/franchise/territories/{first}/assign", json={"partnerId": partner_b})
    assert reassign.status_code == 200, reassign.text
    assert [t["id"] for t in a.get("/api/partner/territories").json()["territories"]] == []
    assert {t["id"] for t in b.get("/api/partner/territories").json()["territories"]} == {first, second}

    no_profile = login(make_user("franchise"))
    empty = no_profile.get("/api/partner/territories")
    assert empty.status_code == 200 and empty.json()["territories"] == []


def test_filtering_and_search(admin):
    _, one_id = _create(admin, state="MH", district="Filter One", city="Pune")
    _, two_id = _create(admin, state="DL", district="Filter Two", city="Delhi")
    assert admin.post(f"/api/admin/franchise/territories/{one_id}/status", json={"status": "active"}).status_code == 200

    def ids(**params):
        r = admin.get("/api/admin/franchise/territories", params=params)
        assert r.status_code == 200, r.text
        return {t["id"] for t in r.json()["territories"]}

    assert one_id in ids(state="mh") and two_id not in ids(state="mh")
    assert two_id in ids(district="filter two") and one_id not in ids(district="filter two")
    assert one_id in ids(city="pune")
    assert one_id in ids(status="active") and two_id not in ids(status="active")
    assert one_id in ids(search="Filter One") and two_id not in ids(search="Filter One")
    assert admin.get("/api/admin/franchise/territories", params={"status": "unknown"}).status_code == 400
    assert admin.get("/api/admin/franchise/territories", params={"partnerId": "bad"}).status_code == 400


def test_admin_authorization_and_franchise_cannot_reach_admin_apis(admin, anon):
    _, territory_id = _create(admin)
    email, partner_id = _partner()
    franchise = login(email)
    finance = login(make_user("hsp_finance"))
    procurement = login(make_user("hsp_procurement"))

    assert finance.get("/api/admin/franchise/territories").status_code == 200
    assert finance.get(f"/api/admin/franchise/territories/{territory_id}").status_code == 200

    calls = [
        ("get", "/api/admin/franchise/territories", None),
        ("get", f"/api/admin/franchise/territories/{territory_id}", None),
        ("post", "/api/admin/franchise/territories", _payload()),
        ("post", f"/api/admin/franchise/territories/{territory_id}/edit", _payload()),
        ("post", f"/api/admin/franchise/territories/{territory_id}/assign", {"partnerId": partner_id}),
        ("post", f"/api/admin/franchise/territories/{territory_id}/status", {"status": "inactive"}),
    ]
    for client, expected in ((procurement, 403), (franchise, 403), (anon, 401)):
        for method, path, body in calls:
            r = getattr(client, method)(path, json=body) if body is not None else getattr(client, method)(path)
            assert r.status_code == expected, (method, path, r.status_code, r.text)

    assert franchise.post("/api/partner/territories", json={}).status_code == 405
    assert franchise.post(f"/api/admin/franchise/territories/{territory_id}/assign",
                          json={"partnerId": partner_id}).status_code == 403


def test_suspension_deactivates_live_assignments(admin):
    email, partner_id = _partner()
    _, territory_id = _create(admin)
    assert admin.post(f"/api/admin/franchise/territories/{territory_id}/assign", json={"partnerId": partner_id}).status_code == 200
    assert admin.post(f"/api/admin/franchise/territories/{territory_id}/status", json={"status": "active"}).status_code == 200

    assert admin.post(f"/api/admin/partners/{partner_id}/status", json={"status": "suspended"}).status_code == 200
    row = sql("select status::text as status from franchise_territories where id = cast(:id as uuid)", id=territory_id)
    assert row["status"] == "inactive"
    assert login(email).get("/api/partner/territories").json()["territories"][0]["status"] == "inactive"

    # Reactivating the franchise must not silently restore a territory an admin deliberately left inactive.
    assert admin.post(f"/api/admin/partners/{partner_id}/status", json={"status": "active"}).status_code == 200
    assert sql("select status::text as status from franchise_territories where id = cast(:id as uuid)", id=territory_id)["status"] == "inactive"


def test_suspension_without_territories_succeeds(admin):
    email, partner_id = _partner()
    other_email, other_partner = _partner()
    _, other_territory = _create(admin)
    assert admin.post(f"/api/admin/franchise/territories/{other_territory}/assign", json={"partnerId": other_partner}).status_code == 200
    assert admin.post(f"/api/admin/franchise/territories/{other_territory}/status", json={"status": "active"}).status_code == 200

    r = admin.post(f"/api/admin/partners/{partner_id}/status", json={"status": "suspended"})
    assert r.status_code == 200, r.text
    assert sql("select status::text as status from partners where id = cast(:id as uuid)", id=partner_id)["status"] == "suspended"
    # Unrelated territory must remain untouched.
    assert sql("select status::text as status, partner_id::text as partner_id from franchise_territories where id = cast(:id as uuid)",
               id=other_territory) == {"status": "active", "partner_id": other_partner}
    assert login(email).get("/api/partner/territories").json()["territories"] == []


def test_suspension_preserves_already_inactive_territories(admin):
    email, partner_id = _partner()
    _, inactive_id = _create(admin)
    _, active_id = _create(admin)
    for tid in (inactive_id, active_id):
        assert admin.post(f"/api/admin/franchise/territories/{tid}/assign", json={"partnerId": partner_id}).status_code == 200
    assert admin.post(f"/api/admin/franchise/territories/{active_id}/status", json={"status": "active"}).status_code == 200

    before = sql("select count(*)::int as n from audit_events where action = 'territory.deactivated_by_partner_status' and entity_id = :id",
                 id=inactive_id)["n"]
    assert admin.post(f"/api/admin/partners/{partner_id}/status", json={"status": "suspended"}).status_code == 200
    assert sql("select status::text as status from franchise_territories where id = cast(:id as uuid)", id=inactive_id)["status"] == "inactive"
    assert sql("select status::text as status from franchise_territories where id = cast(:id as uuid)", id=active_id)["status"] == "inactive"
    after = sql("select count(*)::int as n from audit_events where action = 'territory.deactivated_by_partner_status' and entity_id = :id",
                id=inactive_id)["n"]
    assert after == before


def test_termination_deactivates_active_territory(admin):
    maker = login(make_user("hsp_finance"))
    checker = login(make_user("hsp_finance"))
    email, partner_id = _partner()
    _, territory_id = _create(admin)
    assert admin.post(f"/api/admin/franchise/territories/{territory_id}/assign", json={"partnerId": partner_id}).status_code == 200
    assert admin.post(f"/api/admin/franchise/territories/{territory_id}/status", json={"status": "active"}).status_code == 200
    # Give the franchise a deposit so the real settlement workflow can terminate it.
    sql("update partners set security_deposit_paise = 5000000 where id = cast(:id as uuid)", id=partner_id)

    assert admin.post(f"/api/admin/partners/{partner_id}/status", json={"status": "suspended"}).status_code == 200
    assert sql("select status::text as status from franchise_territories where id = cast(:id as uuid)", id=territory_id)["status"] == "inactive"

    req = maker.post(f"/api/admin/partners/{partner_id}/deposit-settlement",
                     json={"reason": "Agreement ended by mutual consent", "deductions": []})
    assert req.status_code == 200, req.text
    settlement = next(s for s in maker.get("/api/admin/partners").json()["settlements"] if s["number"] == req.json()["number"])
    decide = checker.post(f"/api/admin/deposit-settlements/{settlement['id']}/decide",
                          json={"approve": True, "payoutReference": "UTR-TERR-001"})
    assert decide.status_code == 200, decide.text

    partner = sql("""select status::text as status, security_deposit_paise
                     from partners where id = cast(:id as uuid)""", id=partner_id)
    assert partner["status"] == "terminated"
    assert partner["security_deposit_paise"] == 0
    territory = sql("""select status::text as status, partner_id::text as partner_id
                       from franchise_territories where id = cast(:id as uuid)""", id=territory_id)
    assert territory["status"] == "inactive"
    assert territory["partner_id"] == partner_id  # assignment/history preserved
