"""Phase 1: dedicated franchise application review workflow."""
import uuid

from conftest import login, make_user, sql


def _application(*, status: str = "kyc_pending", deposit: int = 0):
    email = make_user("customer")
    user = sql("select id::text as id from users where email = :e", e=email)
    code = f"HSP-F-{uuid.uuid4().hex[:8]}"
    partner = sql(
        """insert into partners (user_id, code, type, status, city, state, pan, gstin, bank_ifsc,
                                 bank_account_last4, agreement_version, agreement_accepted_at, security_deposit_paise)
           values (cast(:u as uuid), :c, 'franchise', cast(:s as partner_status), 'Nagpur', 'MH',
                   'ABCDE1234F', '27ABCDE1234F1Z5', 'HDFC0001234', '1234', 'HSP-PA-2026.1', now(), :d)
           returning id::text as id""",
        u=user["id"], c=code, s=status, d=deposit,
    )
    return email, partner["id"], code


def test_franchise_dashboard_counts_and_details(admin):
    _, pending_id, _ = _application()
    _, active_id, _ = _application(status="active", deposit=5_000_000)
    _, rejected_id, _ = _application(status="rejected")
    _, suspended_id, _ = _application(status="suspended")

    r = admin.get("/api/admin/franchise/applications")
    assert r.status_code == 200, r.text
    body = r.json()
    by_id = {a["id"]: a for a in body["applications"]}

    assert {pending_id, active_id, rejected_id, suspended_id}.issubset(by_id)
    assert body["counts"]["pending"] >= 1
    assert body["counts"]["active"] >= 1
    assert body["counts"]["rejected"] >= 1
    assert body["counts"]["suspended"] >= 1
    assert body["counts"]["total"] >= 4
    assert body["depositLiabilityPaise"] >= 5_000_000

    detail = by_id[pending_id]
    assert detail["status"] == "kyc_pending"
    assert detail["city"] == "Nagpur"
    assert detail["state"] == "MH"
    assert detail["pan"] == "ABCDE1234F"
    assert detail["gstin"] == "27ABCDE1234F1Z5"
    assert detail["bankIfsc"] == "HDFC0001234"
    assert detail["bankAccountLast4"] == "1234"
    assert detail["agreementVersion"] == "HSP-PA-2026.1"
    assert detail["agreementAcceptedAt"]
    assert detail["email"]

    single = admin.get(f"/api/admin/franchise/applications/{pending_id}")
    assert single.status_code == 200, single.text
    assert single.json()["application"]["id"] == pending_id
    assert admin.get(f"/api/admin/franchise/applications/{uuid.uuid4()}").status_code == 404


def test_franchise_rejection_requires_reason_and_never_promotes(admin):
    email, partner_id, _ = _application()

    assert admin.post(f"/api/admin/franchise/applications/{partner_id}/reject", json={"reason": "   "}).status_code == 400
    r = admin.post(f"/api/admin/franchise/applications/{partner_id}/reject",
                   json={"reason": "KYC documents do not match the application."})
    assert r.status_code == 200, r.text

    row = sql("""select status::text as status, rejection_reason, rejected_at
                 from partners where id = cast(:id as uuid)""", id=partner_id)
    assert row["status"] == "rejected"
    assert row["rejection_reason"] == "KYC documents do not match the application."
    assert row["rejected_at"] is not None

    user = sql("select role::text as role from users where email = :e", e=email)
    assert user["role"] == "customer"

    listed = admin.get("/api/admin/franchise/applications").json()
    entry = next(a for a in listed["applications"] if a["id"] == partner_id)
    assert entry["status"] == "rejected"
    assert entry["rejectionReason"] == "KYC documents do not match the application."
    assert entry["rejectedAt"]

    audit = sql("select count(*)::int as n from audit_events where action = 'partner.application_rejected'")
    assert audit["n"] >= 1

    assert admin.post(f"/api/admin/franchise/applications/{partner_id}/reject",
                      json={"reason": "Second attempt"}).status_code == 400


def test_cannot_reject_an_active_franchise(admin):
    _, partner_id, _ = _application(status="active")
    r = admin.post(f"/api/admin/franchise/applications/{partner_id}/reject", json={"reason": "No longer eligible."})
    assert r.status_code == 400


def test_existing_kyc_verification_is_reused_for_approval(admin):
    email, partner_id, _ = _application()
    r = admin.post(f"/api/admin/partners/{partner_id}/verify")
    assert r.status_code == 200, r.text
    row = sql("""select p.status::text as status, p.kyc_verified_at, u.role::text as role
                 from partners p join users u on u.id = p.user_id where p.id = cast(:id as uuid)""", id=partner_id)
    assert row["status"] == "active"
    assert row["kyc_verified_at"] is not None
    assert row["role"] == "franchise"


def test_franchise_review_is_finance_only(admin, anon):
    _, partner_id, _ = _application()
    finance = login(make_user("hsp_finance"))
    procurement = login(make_user("hsp_procurement"))
    franchise = login(make_user("franchise"))

    assert finance.get("/api/admin/franchise/applications").status_code == 200
    assert finance.get(f"/api/admin/franchise/applications/{partner_id}").status_code == 200
    assert procurement.get("/api/admin/franchise/applications").status_code == 403
    assert franchise.get("/api/admin/franchise/applications").status_code == 403
    assert anon.get("/api/admin/franchise/applications").status_code == 401

    assert procurement.post(f"/api/admin/franchise/applications/{partner_id}/reject",
                            json={"reason": "Not permitted."}).status_code == 403
    assert franchise.post(f"/api/admin/franchise/applications/{partner_id}/reject",
                          json={"reason": "Not permitted."}).status_code == 403


def test_verify_non_pending_and_invalid_partner_status_transitions(admin):
    _, rejected_id, _ = _application(status="rejected")
    assert admin.post(f"/api/admin/partners/{rejected_id}/verify").status_code == 400

    _, active_id, _ = _application(status="active")
    assert admin.post(f"/api/admin/partners/{active_id}/verify").status_code == 400
    assert admin.post(f"/api/admin/partners/{active_id}/status", json={"status": "terminated"}).status_code == 422
    assert admin.post(f"/api/admin/partners/{active_id}/status", json={"status": "bogus"}).status_code == 422


def test_partner_me_reports_own_kyc_status_and_is_ownership_scoped(admin):
    email_a, partner_a, code_a = _application(status="kyc_pending")
    email_b, partner_b, code_b = _application(status="kyc_pending")

    client_a = login(email_a)
    me_a = client_a.get("/api/partner/me")
    assert me_a.status_code == 200, me_a.text
    body_a = me_a.json()["partner"]
    assert body_a["code"] == code_a
    assert body_a["status"] == "kyc_pending"
    assert body_a["kycVerifiedAt"] is None
    assert body_a["rejectionReason"] is None

    # Ownership: authenticated user only sees their own partner record.
    assert body_a["code"] != code_b
    client_b = login(email_b)
    body_b = client_b.get("/api/partner/me").json()["partner"]
    assert body_b["code"] == code_b
    assert body_b["code"] != code_a

    # Rejected status exposes reason to the owning applicant.
    reject = admin.post(f"/api/admin/franchise/applications/{partner_a}/reject",
                        json={"reason": "PAN mismatch"})
    assert reject.status_code == 200, reject.text
    rejected = client_a.get("/api/partner/me").json()["partner"]
    assert rejected["status"] == "rejected"
    assert rejected["rejectionReason"] == "PAN mismatch"
    assert rejected["kycVerifiedAt"] is None

    # Verified status exposes kycVerifiedAt to the owning applicant.
    verify = admin.post(f"/api/admin/partners/{partner_b}/verify")
    assert verify.status_code == 200, verify.text
    verified = client_b.get("/api/partner/me").json()["partner"]
    assert verified["status"] == "active"
    assert verified["kycVerifiedAt"]
    assert verified["rejectionReason"] is None


def _application_for(email: str, *, status: str = "kyc_pending", ptype: str = "franchise"):
    user = sql("select id::text as id from users where email = :e", e=email)
    code = f"HSP-{'F' if ptype == 'franchise' else 'A'}-{uuid.uuid4().hex[:8]}"
    partner = sql(
        """insert into partners (user_id, code, type, status, city, state, pan, gstin, bank_ifsc,
                                 bank_account_last4, agreement_version, agreement_accepted_at)
           values (cast(:u as uuid), :c, :t, cast(:s as partner_status), 'Nagpur', 'MH',
                   'ABCDE1234F', '27ABCDE1234F1Z5', 'HDFC0001234', '1234', 'HSP-PA-2026.1', now())
           returning id::text as id""",
        u=user["id"], c=code, t=ptype, s=status,
    )
    return partner["id"]


def test_verify_partner_preserves_staff_roles(admin):
    for staff_role in ("hsp_admin", "hsp_finance", "hsp_procurement"):
        email = make_user(staff_role)
        partner_id = _application_for(email)
        before = sql("select role::text as role, updated_at from users where email = :e", e=email)
        r = admin.post(f"/api/admin/partners/{partner_id}/verify")
        assert r.status_code == 200, r.text
        row = sql(
            """select p.status::text as status, p.kyc_verified_at, u.role::text as role, u.updated_at
               from partners p join users u on u.id = p.user_id where p.id = cast(:id as uuid)""",
            id=partner_id,
        )
        assert row["status"] == "active"
        assert row["kyc_verified_at"] is not None
        assert row["role"] == staff_role, f"{staff_role} was overwritten"
        assert row["updated_at"] == before["updated_at"], f"{staff_role} updated_at changed without role change"
        role_audits = sql(
            """select count(*)::int as n from audit_events
               where action = 'user.role_changed' and entity = 'user'
                 and entity_id = (select id::text from users where email = :e)""",
            e=email,
        )
        assert role_audits["n"] == 0, f"false role-change audit written for {staff_role}"


def test_verify_partner_promotes_eligible_customer(admin):
    email = make_user("customer")
    partner_id = _application_for(email, ptype="franchise")
    before = sql("select updated_at from users where email = :e", e=email)
    r = admin.post(f"/api/admin/partners/{partner_id}/verify")
    assert r.status_code == 200, r.text
    row = sql(
        """select p.status::text as status, u.role::text as role, u.updated_at
           from partners p join users u on u.id = p.user_id where p.id = cast(:id as uuid)""",
        id=partner_id,
    )
    assert row["status"] == "active"
    assert row["role"] == "franchise"
    assert row["updated_at"] > before["updated_at"]
    audit_row = sql(
        """select before, after from audit_events
           where action = 'user.role_changed' and entity = 'user'
             and entity_id = (select id::text from users where email = :e)
           order by created_at desc limit 1""",
        e=email,
    )
    assert audit_row is not None
    assert audit_row["before"]["role"] == "customer"
    assert audit_row["after"]["role"] == "franchise"
    assert audit_row["after"]["source"] == "partner.kyc_verified"


def test_reverify_active_partner_has_no_false_role_change_audit(admin):
    email = make_user("customer")
    partner_id = _application_for(email)
    assert admin.post(f"/api/admin/partners/{partner_id}/verify").status_code == 200
    count_before = sql(
        """select count(*)::int as n from audit_events
           where action = 'user.role_changed' and entity = 'user'
             and entity_id = (select id::text from users where email = :e)""",
        e=email,
    )["n"]
    r = admin.post(f"/api/admin/partners/{partner_id}/verify")
    assert r.status_code == 400
    count_after = sql(
        """select count(*)::int as n from audit_events
           where action = 'user.role_changed' and entity = 'user'
             and entity_id = (select id::text from users where email = :e)""",
        e=email,
    )["n"]
    assert count_after == count_before


def test_admin_cannot_verify_own_partner_application():
    email = make_user("hsp_admin")
    partner_id = _application_for(email)
    client = login(email)
    r = client.post(f"/api/admin/partners/{partner_id}/verify")
    assert r.status_code == 400
    detail = r.json().get("detail", "")
    assert "own" in detail.lower()
    row = sql(
        """select p.status::text as status, u.role::text as role
           from partners p join users u on u.id = p.user_id where p.id = cast(:id as uuid)""",
        id=partner_id,
    )
    assert row["status"] == "kyc_pending"
    assert row["role"] == "hsp_admin"
