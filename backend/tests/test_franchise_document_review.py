"""Phase 7C-1: finance-only onboarding document review backend coverage."""
import uuid

import pytest

from app.services import franchise_onboarding
from conftest import login, make_user, sql
from test_franchise_onboarding_module import PDF, _make_ready, _partner, _upload

REVIEW_URL = "/api/admin/franchise/onboarding/documents/{file_id}/review"


def _user_id(email: str) -> str:
    return sql("select id::text as id from users where email = :e", e=email)["id"]


def _partner_state(partner_id: str) -> dict:
    return sql(
        """select p.status::text as status, p.kyc_verified_at, p.onboarding_status::text as onboarding_status,
                  p.onboarding_completed_at, u.role::text as role
           from partners p join users u on u.id = p.user_id
           where p.id = cast(:p as uuid)""",
        p=partner_id,
    )


def _file_review_row(file_id: str) -> dict:
    return dict(sql(
        """select review_status, review_note, reviewed_by::text as reviewed_by, reviewed_at
           from files where id = cast(:f as uuid)""",
        f=file_id,
    ))


def _audit_count(action: str, file_id: str) -> int:
    return sql(
        "select count(*)::int as n from audit_events where action = :a and entity_id = :f",
        a=action, f=file_id,
    )["n"]


def _insert_file(partner_id, document_type="gst_certificate", *, kind="document",
                 entity="franchise_onboarding", uploaded_by=None, review_status="submitted"):
    uploader = uploaded_by or sql(
        "select user_id::text as id from partners where id = cast(:p as uuid)", p=partner_id,
    )["id"]
    return sql(
        """insert into files (kind, entity, entity_id, filename, content_type, size_bytes, sha256,
                              storage_key, uploaded_by, document_type, review_status)
           values (:kind, :entity, :e, 'legacy.pdf', 'application/pdf', :s, :h, :k,
                   cast(:u as uuid), :d, :rs) returning id::text as id""",
        kind=kind, entity=entity, e=str(partner_id), s=len(PDF), h="test-sha",
        k="local:test/legacy.pdf", u=uploader, d=document_type, rs=review_status,
    )["id"]


def test_upload_initializes_submitted_review_state():
    email, _, _ = _partner()
    owner = login(email)
    response = _upload(owner)
    assert response.status_code == 200, response.text

    document = response.json()["document"]
    assert document["reviewStatus"] == "submitted"
    assert document["reviewNote"] is None
    assert document["reviewedBy"] is None
    assert document["reviewedAt"] is None

    row = sql(
        """select review_status, review_note, reviewed_by, reviewed_at
           from files where id = cast(:f as uuid)""",
        f=document["id"],
    )
    assert row["review_status"] == "submitted"
    assert row["review_note"] is None and row["reviewed_by"] is None and row["reviewed_at"] is None
    assert sql(
        """select action from audit_events
           where action = 'franchise_onboarding.document_uploaded' and entity_id = :f""",
        f=document["id"],
    )["action"] == "franchise_onboarding.document_uploaded"


def test_finance_can_approve_current_document_and_records_audit():
    email, _, _ = _partner()
    owner = login(email)
    file_id = _upload(owner).json()["document"]["id"]
    finance_email = make_user("hsp_finance")
    finance = login(finance_email)

    response = finance.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved", "note": "Verified"})
    assert response.status_code == 200, response.text
    document = response.json()["document"]
    assert document["id"] == file_id
    assert document["documentType"] == "gst_certificate"
    assert document["reviewStatus"] == "approved"
    assert document["reviewNote"] == "Verified"
    assert document["reviewedBy"] == _user_id(finance_email)
    assert document["reviewedAt"]
    assert document["isCurrent"] is True

    row = sql(
        """select review_status, review_note, reviewed_by::text as reviewed_by, reviewed_at
           from files where id = cast(:f as uuid)""",
        f=file_id,
    )
    assert row["review_status"] == "approved" and row["review_note"] == "Verified"
    assert row["reviewed_by"] == _user_id(finance_email) and row["reviewed_at"]

    event = sql(
        """select actor_id::text as actor_id, actor_role, action, before, after
           from audit_events where action = 'franchise_onboarding.document_approved' and entity_id = :f""",
        f=file_id,
    )
    assert event["actor_id"] == _user_id(finance_email)
    assert event["actor_role"] == "hsp_finance"
    assert event["before"]["review_status"] == "submitted"
    assert event["after"]["review_status"] == "approved"


def test_finance_can_reject_with_mandatory_note():
    email, _, _ = _partner()
    owner = login(email)
    file_id = _upload(owner).json()["document"]["id"]
    finance = login(make_user("hsp_finance"))

    response = finance.post(
        REVIEW_URL.format(file_id=file_id),
        json={"decision": "rejected", "note": "Upload a clearer scan."},
    )
    assert response.status_code == 200, response.text
    document = response.json()["document"]
    assert document["reviewStatus"] == "rejected"
    assert document["reviewNote"] == "Upload a clearer scan."
    assert document["reviewedBy"] and document["reviewedAt"]

    progress = owner.get("/api/partner/onboarding").json()["onboarding"]
    assert progress["documentStatus"]["gstCertificate"] == "rejected"
    assert any("GST certificate" in item and "corrections required" in item for item in progress["missing"])


def test_rejection_without_meaningful_note_fails():
    email, _, _ = _partner()
    owner = login(email)
    file_id = _upload(owner).json()["document"]["id"]
    finance = login(make_user("hsp_finance"))

    bodies = [{"decision": "rejected"}, {"decision": "rejected", "note": ""},
              {"decision": "rejected", "note": "x"}, {"decision": "rejected", "note": "   "}]
    for body in bodies:
        assert finance.post(REVIEW_URL.format(file_id=file_id), json=body).status_code == 400

    row = sql("select review_status from files where id = cast(:f as uuid)", f=file_id)
    assert row["review_status"] == "submitted"


def test_procurement_and_franchise_cannot_review_documents():
    email, _, _ = _partner()
    owner = login(email)
    file_id = _upload(owner).json()["document"]["id"]
    procurement = login(make_user("hsp_procurement"))

    assert procurement.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"}).status_code == 403
    assert owner.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"}).status_code == 403

    admin = login(make_user("hsp_admin"))
    assert admin.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"}).status_code == 200


def test_wrong_entity_and_kind_are_rejected():
    _, partner_id, _ = _partner()
    finance = login(make_user("hsp_finance"))
    wrong_entity = _insert_file(partner_id, "gst_certificate", entity="order")
    wrong_kind = _insert_file(partner_id, None, kind="artwork")

    assert finance.post(REVIEW_URL.format(file_id=wrong_entity), json={"decision": "approved"}).status_code == 400
    assert finance.post(REVIEW_URL.format(file_id=wrong_kind), json={"decision": "approved"}).status_code == 400


def test_document_from_another_partner_uploader_is_rejected():
    _, first_id, _ = _partner()
    _, second_id, _ = _partner()
    other_uploader = sql(
        "select user_id::text as id from partners where id = cast(:p as uuid)", p=second_id,
    )["id"]
    file_id = _insert_file(first_id, "gst_certificate", uploaded_by=other_uploader)
    finance = login(make_user("hsp_finance"))

    response = finance.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"})
    assert response.status_code == 400
    assert "belong" in response.json()["detail"].lower()


def test_non_franchise_partner_document_is_rejected():
    _, partner_id, _ = _partner(kind="associate")
    file_id = _insert_file(partner_id, "gst_certificate")
    finance = login(make_user("hsp_finance"))

    assert finance.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"}).status_code == 400


def test_stale_document_cannot_be_reviewed():
    email, _, _ = _partner()
    owner = login(email)
    old_id = _upload(owner).json()["document"]["id"]
    sql("update files set created_at = now() - interval '1 hour' where id = cast(:f as uuid)", f=old_id)
    new_id = _upload(owner).json()["document"]["id"]
    finance = login(make_user("hsp_finance"))

    stale = finance.post(REVIEW_URL.format(file_id=old_id), json={"decision": "approved"})
    assert stale.status_code == 400
    assert "latest" in stale.json()["detail"].lower()
    assert finance.post(REVIEW_URL.format(file_id=new_id), json={"decision": "approved"}).status_code == 200
    assert finance.post(REVIEW_URL.format(file_id=old_id), json={"decision": "approved"}).status_code == 400


def test_invalid_file_id_and_decision_are_rejected():
    finance = login(make_user("hsp_finance"))
    assert finance.post(REVIEW_URL.format(file_id="not-a-uuid"), json={"decision": "approved"}).status_code == 400
    assert finance.post(REVIEW_URL.format(file_id=str(uuid.uuid4())),
                        json={"decision": "maybe"}).status_code == 422


def test_replacement_upload_invalidates_earlier_approval_for_progress():
    email, partner_id, _ = _partner()
    owner = login(email)
    _make_ready(partner_id)

    ready = owner.get("/api/partner/onboarding").json()["onboarding"]
    assert ready["documentStatus"]["gstCertificate"] == "approved"

    replacement = _upload(owner, "gst_certificate")
    assert replacement.status_code == 200, replacement.text
    pending = owner.get("/api/partner/onboarding").json()["onboarding"]
    assert pending["readyForReview"] is False
    assert pending["documentStatus"]["gstCertificate"] == "submitted"
    assert any("GST certificate" in item and "awaiting review" in item for item in pending["missing"])

    finance = login(make_user("hsp_finance"))
    file_id = replacement.json()["document"]["id"]
    assert finance.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"}).status_code == 200
    approved = owner.get("/api/partner/onboarding").json()["onboarding"]
    assert approved["documentStatus"]["gstCertificate"] == "approved"
    assert approved["readyForReview"] is True


def test_completion_fails_while_latest_document_is_unapproved():
    email, partner_id, _ = _partner(onboarding_status="in_progress")
    owner = login(email)
    _make_ready(partner_id)
    replacement = _upload(owner, "bank_proof")
    assert replacement.status_code == 200, replacement.text
    admin = login(make_user("hsp_admin"))

    blocked = admin.post(f"/api/admin/franchise/onboarding/{partner_id}/complete")
    assert blocked.status_code == 400
    assert "approved" in blocked.json()["detail"].lower()
    assert _partner_state(partner_id)["onboarding_status"] == "in_progress"

    file_id = replacement.json()["document"]["id"]
    assert admin.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"}).status_code == 200
    assert admin.post(f"/api/admin/franchise/onboarding/{partner_id}/complete").status_code == 200
    assert _partner_state(partner_id)["onboarding_status"] == "completed"


def test_document_approval_does_not_activate_partner_or_change_kyc():
    email, partner_id, _ = _partner(onboarding_status="in_progress")
    owner = login(email)
    file_id = _upload(owner).json()["document"]["id"]
    before = _partner_state(partner_id)

    finance = login(make_user("hsp_finance"))
    assert finance.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"}).status_code == 200
    assert _partner_state(partner_id) == before


def test_already_reviewed_document_cannot_be_reviewed_again():
    email, _, _ = _partner()
    owner = login(email)
    file_id = _upload(owner).json()["document"]["id"]
    finance = login(make_user("hsp_finance"))

    first = finance.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"})
    assert first.status_code == 200, first.text
    original = _file_review_row(file_id)

    again = finance.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"})
    assert again.status_code == 400, again.text
    assert "already reviewed" in again.json()["detail"].lower()

    rejected = finance.post(
        REVIEW_URL.format(file_id=file_id),
        json={"decision": "rejected", "note": "Change this scan."},
    )
    assert rejected.status_code == 400, rejected.text
    assert "already reviewed" in rejected.json()["detail"].lower()

    assert _file_review_row(file_id) == original
    assert _audit_count("franchise_onboarding.document_approved", file_id) == 1
    assert _audit_count("franchise_onboarding.document_rejected", file_id) == 0


def test_rejection_records_audit_before_and_after_values():
    email, _, _ = _partner()
    owner = login(email)
    file_id = _upload(owner).json()["document"]["id"]
    finance_email = make_user("hsp_finance")
    finance = login(finance_email)
    reviewer_id = _user_id(finance_email)

    response = finance.post(
        REVIEW_URL.format(file_id=file_id),
        json={"decision": "rejected", "note": "  Needs   a clearer scan.  "},
    )
    assert response.status_code == 200, response.text
    assert response.json()["document"]["reviewNote"] == "Needs a clearer scan."

    event = sql(
        """select actor_id::text as actor_id, actor_role, action, entity, entity_id, before, after
           from audit_events
           where action = 'franchise_onboarding.document_rejected' and entity_id = :f""",
        f=file_id,
    )
    assert event["actor_id"] == reviewer_id
    assert event["actor_role"] == "hsp_finance"
    assert event["action"] == "franchise_onboarding.document_rejected"
    assert event["entity"] == "file"
    assert event["entity_id"] == file_id
    assert event["before"] == {
        "id": file_id,
        "document_type": "gst_certificate",
        "review_status": "submitted",
    }
    assert event["after"]["id"] == file_id
    assert event["after"]["document_type"] == "gst_certificate"
    assert event["after"]["review_status"] == "rejected"
    assert event["after"]["review_note"] == "Needs a clearer scan."
    assert event["after"]["reviewed_by"] == reviewer_id
    assert event["after"]["reviewed_at"]
    assert _audit_count("franchise_onboarding.document_rejected", file_id) == 1


@pytest.mark.parametrize(
    "note, expected_status, expected_note",
    [
        pytest.param("abcde", 200, "abcde", id="five-normalized-chars"),
        pytest.param("abcd", 400, None, id="four-normalized-chars"),
        pytest.param("x" * 1000, 200, "x" * 1000, id="exactly-1000-chars"),
        pytest.param("x" * 1001, 400, None, id="over-1000-chars"),
        pytest.param("  Good   scan  please  ", 200, "Good scan please", id="internal-whitespace-normalization"),
        pytest.param("a    b", 400, None, id="normalized-short-internal-whitespace"),
        pytest.param(" \t\n ", 400, None, id="whitespace-only"),
    ],
)
def test_rejection_note_length_and_whitespace_boundaries(note, expected_status, expected_note):
    email, _, _ = _partner()
    owner = login(email)
    file_id = _upload(owner).json()["document"]["id"]
    finance = login(make_user("hsp_finance"))

    response = finance.post(
        REVIEW_URL.format(file_id=file_id),
        json={"decision": "rejected", "note": note},
    )
    assert response.status_code == expected_status, response.text

    row = _file_review_row(file_id)
    if expected_status == 200:
        assert response.json()["document"]["reviewNote"] == expected_note
        assert row["review_status"] == "rejected"
        assert row["review_note"] == expected_note
        assert row["reviewed_by"] and row["reviewed_at"]
        assert _audit_count("franchise_onboarding.document_rejected", file_id) == 1
    else:
        assert row["review_status"] == "submitted"
        assert row["review_note"] is None
        assert row["reviewed_by"] is None
        assert row["reviewed_at"] is None
        assert _audit_count("franchise_onboarding.document_rejected", file_id) == 0


def test_review_update_rolls_back_when_audit_insert_fails(monkeypatch):
    email, _, _ = _partner()
    owner = login(email)
    file_id = _upload(owner).json()["document"]["id"]
    finance = login(make_user("hsp_finance"))

    def fail_audit(*args, **kwargs):
        raise RuntimeError("audit insert failed")

    monkeypatch.setattr(franchise_onboarding, "audit", fail_audit)

    response = finance.post(REVIEW_URL.format(file_id=file_id), json={"decision": "approved"})
    assert response.status_code == 500, response.text

    row = _file_review_row(file_id)
    assert row["review_status"] == "submitted"
    assert row["review_note"] is None
    assert row["reviewed_by"] is None
    assert row["reviewed_at"] is None
    assert _audit_count("franchise_onboarding.document_approved", file_id) == 0
