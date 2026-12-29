"""Phase 3: approved-franchise onboarding and self-service profile management."""
import uuid

from conftest import login, make_user, sql

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
PROFILE = {
    "businessName": "Onboarding Test Franchise",
    "contactName": "Test Contact",
    "contactEmail": "contact.onboarding@hsp.test",
    "contactPhone": "+91 98765 43210",
    "businessAddress": "12 Test Road, Civil Lines",
    "city": "Nagpur",
    "state": "MH",
    "businessDistrict": "Nagpur",
    "businessPostalCode": "440001",
}
PROFILE_SQL = {
    "business_name": PROFILE["businessName"],
    "contact_name": PROFILE["contactName"],
    "contact_email": PROFILE["contactEmail"],
    "contact_phone": PROFILE["contactPhone"],
    "business_address": PROFILE["businessAddress"],
    "city": PROFILE["city"],
    "state": PROFILE["state"],
    "business_district": PROFILE["businessDistrict"],
    "business_postal_code": PROFILE["businessPostalCode"],
}
DOCUMENTS = ("gst_certificate", "address_proof", "bank_proof")


def _partner(*, status="active", kind="franchise", kyc=True, agreement="HSP-PA-2026.1",
             accepted=True, onboarding_status="not_started"):
    role = "franchise" if status == "active" and kind == "franchise" else "customer"
    email = make_user(role)
    user = sql("select id::text as id from users where email = :e", e=email)
    token = uuid.uuid4().hex[:10]
    code = f"HSP-{'F' if kind == 'franchise' else 'A'}-ONB-{token}"
    partner = sql(
        f"""insert into partners (user_id, code, type, status, city, state, pan, gstin, bank_ifsc,
                                   bank_account_last4, agreement_version, agreement_accepted_at, kyc_verified_at,
                                   onboarding_status)
            values (cast(:u as uuid), :c, cast(:t as partner_type), cast(:s as partner_status), 'Nagpur', 'MH',
                    'ABCDE1234F', '27ABCDE1234F1Z5', 'HDFC0001234', '1234', :av,
                    {'now()' if accepted else 'null'}, {'now()' if kyc else 'null'},
                    cast(:o as partner_onboarding_status))
            returning id::text as id""",
        u=user["id"], c=code, t=kind, s=status, av=agreement, o=onboarding_status,
    )
    return email, partner["id"], code


def _territory(partner_id, status="active"):
    token = uuid.uuid4().hex[:10]
    return sql(
        """insert into franchise_territories (name, state, district, city, status, partner_id)
           values (:n, 'MH', 'Nagpur', 'Nagpur', cast(:s as territory_status), cast(:p as uuid))
           returning id::text as id""",
        n=f"Onboarding Area {token}", s=status, p=partner_id,
    )["id"]


def _insert_document(partner_id, document_type, review_status="approved"):
    uploader = sql("select user_id::text as id from partners where id = cast(:p as uuid)", p=partner_id)["id"]
    return sql(
        """insert into files (kind, entity, entity_id, filename, content_type, size_bytes, sha256,
                              storage_key, uploaded_by, document_type, review_status, review_note,
                              reviewed_by, reviewed_at)
           values ('document', 'franchise_onboarding', :e, :f, 'application/pdf', :s, :h, :k,
                   cast(:u as uuid), :d, :rs, null, cast(:rb as uuid),
                   case when :rs = 'approved' then now() else null end) returning id::text as id""",
        e=partner_id, f=f"{document_type}.pdf", s=len(PDF), h="test-sha", k="local:test/placeholder.pdf",
        u=uploader, rb=uploader, d=document_type, rs=review_status,
    )["id"]


def _make_ready(partner_id):
    assignments = ", ".join(f"{k} = :{k}" for k in PROFILE_SQL)
    sql(f"update partners set {assignments}, agreement_version = 'HSP-PA-2026.1', agreement_accepted_at = now() "
        f"where id = cast(:p as uuid)", **PROFILE_SQL, p=partner_id)
    for document_type in DOCUMENTS:
        _insert_document(partner_id, document_type)
    _territory(partner_id)


def _upload(client, document_type="gst_certificate"):
    return client.post("/api/partner/onboarding/documents",
                       data={"documentType": document_type},
                       files={"file": (f"{document_type}.pdf", PDF, "application/pdf")})


def _complete_payload():
    return dict(PROFILE)


def test_approved_franchise_profile_view_edit_and_ownership_isolation():
    email, partner_id, code = _partner()
    client = login(email)

    before = sql("select pan, gstin, bank_ifsc, bank_account_last4, agreement_version, agreement_accepted_at "
                 "from partners where id = cast(:p as uuid)", p=partner_id)
    view = client.get("/api/partner/onboarding")
    assert view.status_code == 200, view.text
    data = view.json()
    assert data["partner"]["code"] == code
    assert data["onboarding"]["status"] == "not_started"
    assert "Business name" in data["onboarding"]["missing"]
    assert "pan" not in data["profile"] and "gstin" not in data["profile"]
    assert "bankIfsc" not in data["profile"] and "bankAccountLast4" not in data["profile"]

    saved = client.post("/api/partner/onboarding/profile", json=_complete_payload())
    assert saved.status_code == 200, saved.text
    assert saved.json()["onboarding"]["status"] == "in_progress"
    assert saved.json()["profile"]["businessName"] == PROFILE["businessName"]
    after = sql("select pan, gstin, bank_ifsc, bank_account_last4, agreement_version, agreement_accepted_at "
                "from partners where id = cast(:p as uuid)", p=partner_id)
    assert after == before

    other_email, other_id, other_code = _partner()
    other = login(other_email)
    own = other.get("/api/partner/onboarding").json()
    assert own["partner"]["code"] == other_code
    assert own["partner"]["code"] != code
    other_payload = {**PROFILE, "businessName": "Other Franchise Profile"}
    assert other.post("/api/partner/onboarding/profile", json=other_payload).status_code == 200
    assert sql("select business_name from partners where id = cast(:p as uuid)", p=partner_id)["business_name"] == PROFILE["businessName"]
    assert sql("select business_name from partners where id = cast(:p as uuid)", p=other_id)["business_name"] == "Other Franchise Profile"


def test_required_steps_status_transitions_and_premature_completion(admin):
    email, partner_id, _ = _partner()
    client = login(email)
    assert admin.post(f"/api/admin/franchise/onboarding/{partner_id}/complete").status_code == 400

    assert client.post("/api/partner/onboarding/profile", json=_complete_payload()).status_code == 200
    assert client.post("/api/partner/onboarding/agreement").status_code == 200
    file_ids = []
    for document_type in DOCUMENTS:
        uploaded = _upload(client, document_type)
        assert uploaded.status_code == 200, uploaded.text
        document = uploaded.json()["document"]
        assert document["reviewStatus"] == "submitted"
        file_ids.append(document["id"])
    for file_id in file_ids:
        reviewed = admin.post(f"/api/admin/franchise/onboarding/documents/{file_id}/review",
                              json={"decision": "approved"})
        assert reviewed.status_code == 200, reviewed.text
    before_territory = client.get("/api/partner/onboarding").json()
    assert before_territory["onboarding"]["status"] == "in_progress"
    assert before_territory["onboarding"]["readyForReview"] is False
    assert admin.post(f"/api/admin/franchise/onboarding/{partner_id}/complete").status_code == 400

    _territory(partner_id)
    ready = client.get("/api/partner/onboarding").json()
    assert ready["onboarding"]["readyForReview"] is True
    assert all(step["complete"] for step in ready["onboarding"]["steps"][:4])
    assert ready["onboarding"]["steps"][4]["complete"] is False

    completed = admin.post(f"/api/admin/franchise/onboarding/{partner_id}/complete")
    assert completed.status_code == 200, completed.text
    payload = completed.json()["onboarding"]
    assert payload["onboarding"]["status"] == "completed"
    assert payload["onboarding"]["steps"][4]["complete"] is True
    assert client.post("/api/partner/onboarding/agreement").status_code == 400


def test_agreement_acceptance_version_and_audit():
    email, partner_id, _ = _partner(agreement="HSP-PA-2025.1")
    client = login(email)
    view = client.get("/api/partner/onboarding").json()
    assert view["agreement"]["acceptedVersion"] == "HSP-PA-2025.1"
    assert any("current agreement version" in m for m in view["onboarding"]["missing"])

    accepted = client.post("/api/partner/onboarding/agreement")
    assert accepted.status_code == 200, accepted.text
    row = sql("select agreement_version, agreement_accepted_by::text as accepted_by, "
              "onboarding_status::text as status from partners where id = cast(:p as uuid)", p=partner_id)
    assert row["agreement_version"] == "HSP-PA-2026.1"
    assert row["accepted_by"] == sql("select id::text as id from users where email = :e", e=email)["id"]
    assert row["status"] == "in_progress"
    assert sql("select action from audit_events where action = 'franchise_onboarding.agreement_accepted' "
               "and entity_id = :p", p=partner_id)["action"] == "franchise_onboarding.agreement_accepted"


def test_admin_onboarding_authorization(admin):
    _, partner_id, _ = _partner()
    admin_list = admin.get("/api/admin/franchise/onboarding")
    assert admin_list.status_code == 200, admin_list.text
    assert admin.get(f"/api/admin/franchise/onboarding/{partner_id}").status_code == 200

    procurement = login(make_user("hsp_procurement"))
    finance = login(make_user("hsp_finance"))
    client = login(_partner()[0])
    for user in (procurement, client):
        assert user.get("/api/admin/franchise/onboarding").status_code == 403
        assert user.get(f"/api/admin/franchise/onboarding/{partner_id}").status_code == 403
        assert user.post(f"/api/admin/franchise/onboarding/{partner_id}/complete").status_code == 403
    assert finance.get("/api/admin/franchise/onboarding").status_code == 200
    assert admin.get("/api/admin/franchise/onboarding/00000000-0000-0000-0000-000000000000").status_code == 404


def test_ineligible_partners_cannot_complete_onboarding(admin):
    cases = [
        {"status": "rejected", "kyc": True},
        {"status": "suspended", "kyc": True},
        {"status": "terminated", "kyc": True},
        {"status": "active", "kyc": False},
        {"status": "active", "kyc": True, "kind": "associate"},
    ]
    for case in cases:
        _, partner_id, code = _partner(**case)
        _make_ready(partner_id)
        response = admin.post(f"/api/admin/franchise/onboarding/{partner_id}/complete")
        # A non-franchise partner has no onboarding record at all; other ineligible franchises are rejected.
        expected = 404 if case.get("kind") == "associate" else 400
        assert response.status_code == expected, (code, response.text)
        row = sql("select onboarding_status::text as status from partners where id = cast(:p as uuid)", p=partner_id)
        assert row["status"] == "not_started"


def test_franchise_document_access_is_owner_and_admin_only(admin, anon):
    email, partner_id, file_id = None, None, None
    email, partner_id, _ = _partner()
    owner = login(email)
    uploaded = _upload(owner)
    assert uploaded.status_code == 200, uploaded.text
    file_id = uploaded.json()["document"]["id"]

    assert owner.get(f"/api/files/{file_id}").status_code == 200
    assert admin.get(f"/api/files/{file_id}").status_code == 200
    assert anon.get(f"/api/files/{file_id}").status_code == 401
    assert login(make_user("hsp_procurement")).get(f"/api/files/{file_id}").status_code == 404
    assert login(_partner()[0]).get(f"/api/files/{file_id}").status_code == 404


def test_admin_onboarding_queue_filters_and_counts(admin):
    _, first_id, first_code = _partner(onboarding_status="in_progress")
    _, second_id, _ = _partner()
    _make_ready(first_id)
    assert admin.post(f"/api/admin/franchise/onboarding/{first_id}/complete").status_code == 200

    all_rows = admin.get("/api/admin/franchise/onboarding").json()
    assert all_rows["counts"]["total"] >= 2
    assert all_rows["counts"]["completed"] >= 1
    assert all_rows["counts"]["notStarted"] >= 1

    filtered = admin.get("/api/admin/franchise/onboarding", params={"status": "not_started"}).json()
    assert all(row["onboardingStatus"] == "not_started" for row in filtered["rows"])
    assert second_id in [row["id"] for row in filtered["rows"]]
    searched = admin.get("/api/admin/franchise/onboarding", params={"search": first_code}).json()
    assert [row["id"] for row in searched["rows"]] == [first_id]
