"""Approved-franchise onboarding and self-service business profile.

Onboarding lives on the existing partner record: there is deliberately no second onboarding table. Progress is
derived from the franchise's own profile, documents, agreement version and active territory; only HSP admin/finance
can move the status to `completed`. KYC, approval, territory and agreement lifecycle rules are left unchanged.
"""
import re

from sqlalchemy import Connection

from ..audit import audit
from ..db import all_, one, run
from ..errors import fail
from . import territories
from .common import FINANCE, is_email, is_uuid, partner_for_user
from .partners import AGREEMENT_VERSION

STATUSES = ("not_started", "in_progress", "completed")
DOCUMENT_LABELS = {
    "gst_certificate": "GST certificate",
    "address_proof": "Business address proof",
    "bank_proof": "Bank account proof",
}
DOCUMENT_TYPES = tuple(DOCUMENT_LABELS)
PROFILE_FIELDS = {
    "business_name": ("Business name", 160),
    "contact_name": ("Contact person", 120),
    "contact_email": ("Contact email", 200),
    "contact_phone": ("Contact phone", 40),
    "business_address": ("Business address", 500),
    "city": ("City or service area", 120),
    "state": ("State", 80),
    "business_district": ("District", 120),
    "business_postal_code": ("Postal code", 20),
}
PHONE_RE = re.compile(r"\+?[0-9][0-9()\-\s]{6,29}")
POSTAL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 \-]{2,18}")


def _require_admin(actor):
    if not actor or actor.role not in FINANCE:
        fail("Only HSP admin or finance can review onboarding.")


def _text(value, label: str, limit: int) -> str:
    clean = " ".join(str(value or "").split())
    if not clean:
        fail(f"{label} is required.")
    if len(clean) > limit:
        fail(f"{label} must be {limit} characters or fewer.")
    return clean


def _profile_values(values) -> dict[str, str]:
    cleaned: dict[str, str] = {}
    for field, (label, limit) in PROFILE_FIELDS.items():
        value = values.get(field, "")
        if field == "contact_email":
            email = str(value or "").strip().lower()
            if not is_email(email):
                fail("Enter a valid contact email.")
            cleaned[field] = email[:limit]
        elif field == "contact_phone":
            phone = str(value or "").strip()
            if not PHONE_RE.fullmatch(phone):
                fail("Enter a valid contact phone number.")
            cleaned[field] = phone[:limit]
        elif field == "business_postal_code":
            postal = str(value or "").strip().upper()
            if not POSTAL_RE.fullmatch(postal):
                fail("Enter a valid postal code.")
            cleaned[field] = postal[:limit]
        else:
            cleaned[field] = _text(value, label, limit)
    return cleaned


def _eligibility(partner) -> tuple[bool, str | None]:
    if not partner:
        return False, "No franchise profile is linked to this account."
    if partner.get("type") != "franchise":
        return False, "Onboarding applies to franchise partners only."
    status = partner.get("status")
    if status in ("rejected", "suspended", "terminated"):
        return False, f"{status.capitalize()} franchises cannot complete onboarding."
    if status != "active":
        return False, "The franchise must be approved and active before onboarding."
    if not partner.get("kyc_verified_at"):
        return False, "KYC verification is pending."
    return True, None


def require_own_eligible_partner(conn: Connection, user, *, lock: bool = False):
    """Franchise-only, session-scoped partner lookup. Never accepts a partner id from the caller."""
    if not user or user.role != "franchise":
        fail("Only franchise users can manage onboarding.")
    partner = one(
        conn,
        f"select * from partners where user_id = cast(:u as uuid) {'for update' if lock else ''}",
        u=user.id,
    )
    if not partner or partner["type"] != "franchise":
        fail("No franchise profile is linked to this account.")
    eligible, reason = _eligibility(partner)
    if not eligible:
        fail(reason)
    if partner["onboarding_status"] == "completed":
        fail("Onboarding is already completed. Contact HSP for changes.")
    return partner


def _partner_row(conn: Connection, partner_id, *, lock: bool = False):
    if not is_uuid(partner_id):
        return None
    return one(conn, f"""select p.*, u.name as user_name, u.email as user_email, u.phone as user_phone
                         from partners p join users u on u.id = p.user_id
                         where p.id = cast(:id as uuid) {'for update of p' if lock else ''}""", id=partner_id)


def _documents_for(conn: Connection, partner_ids: list[str]) -> dict[str, list[dict]]:
    """Latest onboarding document per required type; uploads never delete earlier versions."""
    if not partner_ids:
        return {}
    rows = all_(conn, """select f.entity_id::text as partner_id, f.id::text, f.document_type, f.filename,
                                f.content_type, f.size_bytes, f.created_at, u.name as uploaded_by_name,
                                 f.review_status, f.review_note, f.reviewed_by::text as reviewed_by,
                                 f.reviewed_at, true as is_current
                         from files f left join users u on u.id = f.uploaded_by
                         where f.kind = 'document' and f.entity = 'franchise_onboarding'
                           and f.document_type = any(cast(:types as text[]))
                           and f.entity_id = any(cast(:ids as text[]))
                         order by f.entity_id, f.created_at desc, f.id desc""",
                types=list(DOCUMENT_TYPES), ids=partner_ids)
    latest: dict[tuple[str, str], dict] = {}
    for row in rows:
        key = (row["partner_id"], row["document_type"])
        latest.setdefault(key, {k: v for k, v in row.items() if k != "partner_id"})
    result: dict[str, list[dict]] = {}
    for (partner_id, _), row in latest.items():
        result.setdefault(partner_id, []).append(row)
    for partner_id, docs in result.items():
        by_type = {d["document_type"]: d for d in docs}
        result[partner_id] = [by_type[t] for t in DOCUMENT_TYPES if t in by_type]
    return result


def _documents(conn: Connection, partner_id):
    return _documents_for(conn, [str(partner_id)]).get(str(partner_id), [])


def _document_status(document: dict | None) -> str:
    """Backend-derived status for the latest document of a required type."""
    if not document:
        return "missing"
    return document.get("review_status") or "submitted"


def _documents_ready(documents: list[dict]) -> bool:
    """Every required type must have an approved latest document; older approvals never count."""
    by_type = {d.get("document_type"): d for d in documents}
    return all(_document_status(by_type.get(doc_type)) == "approved" for doc_type in DOCUMENT_TYPES)


def _document_requirement(doc_type: str, document: dict | None) -> str:
    label = DOCUMENT_LABELS[doc_type]
    status = _document_status(document)
    if status == "missing":
        return label
    if status == "submitted":
        return f"{label}: awaiting review"
    if status == "rejected":
        return f"{label}: corrections required"
    return f"{label}: approval required"


def _active_territories_for(conn: Connection, partner_ids: list[str]) -> dict[str, int]:
    if not partner_ids:
        return {}
    rows = all_(conn, """select partner_id::text as partner_id, count(*)::int as n
                         from franchise_territories
                         where status = 'active' and partner_id = any(cast(:ids as uuid[]))
                         group by partner_id""", ids=partner_ids)
    return {r["partner_id"]: r["n"] for r in rows}


def _active_territories(conn: Connection, partner_id) -> int:
    return _active_territories_for(conn, [str(partner_id)]).get(str(partner_id), 0)


def _safe_profile(partner) -> dict:
    """Only non-sensitive profile fields; PAN/GSTIN/bank details stay out of onboarding responses."""
    return {field: partner.get(field) for field in PROFILE_FIELDS}


def _progress(partner, documents, active_territory_count: int) -> dict:
    eligible, reason = _eligibility(partner)
    status = partner.get("onboarding_status") or "not_started"
    by_type = {d["document_type"]: d for d in documents if d.get("document_type")}

    missing_profile = [label for field, (label, _) in PROFILE_FIELDS.items() if not str(partner.get(field) or "").strip()]
    missing_documents = [_document_requirement(doc_type, by_type.get(doc_type))
                         for doc_type in DOCUMENT_LABELS if _document_status(by_type.get(doc_type)) != "approved"]
    agreement_ok = partner.get("agreement_version") == AGREEMENT_VERSION and bool(partner.get("agreement_accepted_at"))
    missing_agreement = [] if agreement_ok else [f"Accept the current agreement version ({AGREEMENT_VERSION})."]
    missing_territory = [] if active_territory_count else ["At least one active assigned territory is required."]

    missing = missing_profile + missing_documents + missing_agreement + missing_territory
    if not eligible:
        missing.insert(0, reason or "Franchise is not eligible for onboarding.")
    requirements_met = not (missing_profile or missing_documents or missing_agreement or missing_territory)
    ready_for_review = bool(eligible and requirements_met and status != "completed")

    steps = [
        {"key": "profile", "label": "Business profile", "complete": not missing_profile, "requirements": missing_profile},
        {"key": "documents", "label": "Business documents", "complete": not missing_documents, "requirements": missing_documents},
        {"key": "agreement", "label": "Franchise agreement", "complete": agreement_ok, "requirements": missing_agreement},
        {"key": "territory", "label": "Territory information", "complete": bool(active_territory_count), "requirements": missing_territory},
        {"key": "review", "label": "Final onboarding review", "complete": status == "completed",
         "requirements": ["Pending HSP review."] if ready_for_review else ([] if status == "completed" else ["Complete all earlier steps."])},
    ]
    return {
        "status": status,
        "eligible": eligible,
        "eligibility_reason": reason,
        "steps": steps,
        "missing": missing,
        "document_status": {doc_type: _document_status(by_type.get(doc_type)) for doc_type in DOCUMENT_TYPES},
        "ready_for_review": ready_for_review,
        "completed_at": partner.get("onboarding_completed_at"),
        "agreement_version": AGREEMENT_VERSION,
    }


def _empty_overview(reason: str) -> dict:
    return {
        "partner": None,
        "profile": None,
        "documents": [],
        "territories": [],
        "onboarding": {
            "status": "not_started", "eligible": False, "eligibility_reason": reason,
            "steps": [], "missing": [reason],
            "document_status": {doc_type: "missing" for doc_type in DOCUMENT_TYPES},
            "ready_for_review": False,
            "completed_at": None, "agreement_version": AGREEMENT_VERSION,
        },
        "agreement": {"version": AGREEMENT_VERSION, "accepted_version": None, "accepted_at": None, "accepted_by": None},
        "document_types": [{"key": key, "label": label} for key, label in DOCUMENT_LABELS.items()],
        "can_edit": False,
    }


def overview(conn: Connection, user) -> dict:
    """Franchise's own read-only onboarding view, scoped strictly by the session user's partner row."""
    if not user or user.role != "franchise":
        fail("Only franchise users can view onboarding.")
    partner = partner_for_user(conn, user.id)
    if not partner or partner["type"] != "franchise":
        return _empty_overview("No franchise profile is linked to this account.")
    documents = _documents(conn, partner["id"])
    active = _active_territories(conn, partner["id"])
    progress = _progress(partner, documents, active)
    return {
        "partner": {k: partner.get(k) for k in ("id", "code", "type", "status", "kyc_verified_at")},
        "profile": _safe_profile(partner),
        "documents": documents,
        "territories": territories.for_partner(conn, str(partner["id"])),
        "onboarding": progress,
        "agreement": {
            "version": AGREEMENT_VERSION,
            "accepted_version": partner.get("agreement_version"),
            "accepted_at": partner.get("agreement_accepted_at"),
            "accepted_by": partner.get("agreement_accepted_by"),
        },
        "document_types": [{"key": key, "label": label} for key, label in DOCUMENT_LABELS.items()],
        "can_edit": bool(progress["eligible"] and progress["status"] != "completed"),
    }


def mark_started(conn: Connection, actor, partner) -> None:
    """First franchise mutation starts onboarding; it never completes it."""
    if partner.get("onboarding_status") != "not_started":
        return
    run(conn, """update partners set onboarding_status = cast(:s as partner_onboarding_status),
                      onboarding_started_at = coalesce(onboarding_started_at, now()), updated_at = now()
                 where id = cast(:id as uuid)""", s="in_progress", id=partner["id"])
    audit(conn, actor, "franchise_onboarding.started", "partner", partner["id"],
          {"onboardingStatus": "not_started"}, {"onboardingStatus": "in_progress"})


def update_profile(conn: Connection, user, values) -> dict:
    partner = require_own_eligible_partner(conn, user, lock=True)
    cleaned = _profile_values(values)
    before = {field: partner.get(field) for field in cleaned}
    assignments = ", ".join(f"{field} = :{field}" for field in cleaned)
    run(conn, f"update partners set {assignments}, updated_at = now() where id = cast(:id as uuid)",
        **cleaned, id=partner["id"])
    mark_started(conn, user, partner)
    audit(conn, user, "franchise_onboarding.profile_updated", "partner", partner["id"], before, cleaned)
    return overview(conn, user)


def accept_agreement(conn: Connection, user) -> dict:
    partner = require_own_eligible_partner(conn, user, lock=True)
    before = {
        "agreement_version": partner.get("agreement_version"),
        "agreement_accepted_at": partner.get("agreement_accepted_at"),
    }
    run(conn, """update partners set agreement_version = :v, agreement_accepted_at = now(),
                      agreement_accepted_by = cast(:u as uuid), updated_at = now()
                 where id = cast(:id as uuid)""",
        v=AGREEMENT_VERSION, u=user.id, id=partner["id"])
    mark_started(conn, user, partner)
    audit(conn, user, "franchise_onboarding.agreement_accepted", "partner", partner["id"], before,
          {"agreement_version": AGREEMENT_VERSION, "agreement_accepted_by": user.id})
    return overview(conn, user)


def list_for_admin(conn: Connection, actor, *, status: str | None = None, search: str | None = None) -> dict:
    """Admin/finance queue with derived progress. Never returns KYC/bank fields."""
    _require_admin(actor)
    partners = all_(conn, """select p.id::text as id, p.code, p.status::text as partner_status, p.type::text as partner_type,
                                    p.kyc_verified_at, p.onboarding_status::text as onboarding_status,
                                    p.onboarding_completed_at, p.agreement_version, p.agreement_accepted_at,
                                    p.business_name, p.contact_name, p.contact_email, p.contact_phone,
                                    p.business_address, p.city, p.state, p.business_district, p.business_postal_code,
                                    u.name as user_name, u.email as user_email, u.phone as user_phone
                             from partners p join users u on u.id = p.user_id
                             where p.type = 'franchise' order by p.created_at desc""")
    ids = [p["id"] for p in partners]
    docs = _documents_for(conn, ids)
    active = _active_territories_for(conn, ids)
    rows = []
    for partner in partners:
        progress = _progress(partner, docs.get(partner["id"], []), active.get(partner["id"], 0))
        rows.append({
            "id": partner["id"],
            "code": partner["code"],
            "name": partner.get("user_name") or partner.get("business_name"),
            "email": partner.get("user_email"),
            "partner_status": partner["partner_status"],
            "kyc_verified_at": partner["kyc_verified_at"],
            "onboarding_status": progress["status"],
            "ready_for_review": progress["ready_for_review"],
            "missing": progress["missing"],
            "steps": progress["steps"],
            "completed_at": progress["completed_at"],
        })

    counts = {
        "total": len(rows),
        "not_started": sum(r["onboarding_status"] == "not_started" for r in rows),
        "in_progress": sum(r["onboarding_status"] == "in_progress" for r in rows),
        "completed": sum(r["onboarding_status"] == "completed" for r in rows),
        "ready_for_review": sum(r["ready_for_review"] for r in rows),
    }
    if status:
        if status not in STATUSES:
            fail("Unknown onboarding status.")
        rows = [r for r in rows if r["onboarding_status"] == status]
    query = str(search or "").strip().lower()
    if query:
        rows = [r for r in rows if query in " ".join(
            str(r.get(key) or "").lower() for key in ("code", "name", "email")).strip()]
    return {"rows": rows, "counts": counts}


def admin_detail(conn: Connection, actor, partner_id) -> dict | None:
    _require_admin(actor)
    partner = _partner_row(conn, partner_id)
    if not partner or partner["type"] != "franchise":
        return None
    documents = _documents(conn, partner["id"])
    active = _active_territories(conn, partner["id"])
    progress = _progress(partner, documents, active)
    completed_by = None
    if partner.get("onboarding_completed_by"):
        user = one(conn, "select name, email from users where id = cast(:id as uuid)", id=partner["onboarding_completed_by"])
        completed_by = (user or {}).get("name") or (user or {}).get("email")
    return {
        "partner": {
            "id": str(partner["id"]), "code": partner["code"], "status": partner["status"],
            "type": partner["type"], "name": partner.get("user_name"), "email": partner.get("user_email"),
            "phone": partner.get("user_phone"), "kyc_verified_at": partner["kyc_verified_at"],
        },
        "profile": _safe_profile(partner),
        "documents": documents,
        "territories": territories.for_partner(conn, str(partner["id"])),
        "onboarding": {**progress, "completed_by": completed_by},
        "agreement": {
            "version": AGREEMENT_VERSION,
            "accepted_version": partner.get("agreement_version"),
            "accepted_at": partner.get("agreement_accepted_at"),
            "accepted_by": partner.get("agreement_accepted_by"),
        },
    }


def review_document(conn: Connection, actor, file_id: str, decision: str, note: str | None = None) -> dict:
    """Finance-only review of the current onboarding document version. Never changes partner state."""
    _require_admin(actor)
    if decision not in ("approved", "rejected"):
        fail("Unknown decision.")
    clean_note = " ".join(str(note or "").split())
    if decision == "rejected" and len(clean_note) < 5:
        fail("Say what needs to change.")
    if len(clean_note) > 1000:
        fail("Review note must be 1000 characters or fewer.")
    if not is_uuid(file_id):
        fail("Onboarding document not found.")

    requested = one(conn, """select id::text as id, kind, entity, entity_id::text as entity_id,
                                    uploaded_by::text as uploaded_by, document_type, review_status
                             from files where id = cast(:id as uuid)""", id=file_id)
    if (not requested or requested["kind"] != "document" or requested["entity"] != "franchise_onboarding"
            or requested["document_type"] not in DOCUMENT_LABELS):
        fail("Onboarding document not found.")

    # Lock the partner row first: uploads take the same lock, so a review cannot race a replacement upload.
    partner = _partner_row(conn, requested["entity_id"], lock=True)
    if not partner or partner["type"] != "franchise":
        fail("Onboarding document not found.")
    if str(requested["uploaded_by"]) != str(partner["user_id"]):
        fail("Onboarding document does not belong to this partner.")

    current = one(conn, """select id::text as id, review_status
                           from files
                           where kind = 'document' and entity = 'franchise_onboarding'
                             and entity_id = :p and document_type = :d
                           order by created_at desc, id desc
                           limit 1 for update""", p=str(partner["id"]), d=requested["document_type"])
    if not current or current["id"] != file_id:
        fail("Only the latest document version can be reviewed.")
    if current["review_status"] != "submitted":
        fail("Document already reviewed.")

    before = {k: requested.get(k) for k in ("id", "document_type", "review_status")}
    row = one(conn, """update files set review_status = :d, review_note = :n,
                              reviewed_by = cast(:u as uuid), reviewed_at = now()
                       where id = cast(:id as uuid) and review_status = 'submitted'
                       returning id::text, document_type, review_status, review_note,
                                 reviewed_by::text as reviewed_by, reviewed_at""",
              d=decision, n=clean_note or None, u=actor.id, id=file_id)
    if not row:
        fail("Document already reviewed.")
    audit(conn, actor, f"franchise_onboarding.document_{decision}", "file", file_id, before, {
        "id": row["id"], "document_type": row["document_type"], "review_status": row["review_status"],
        "review_note": row["review_note"], "reviewed_by": row["reviewed_by"], "reviewed_at": row["reviewed_at"],
    })
    return {
        "id": row["id"],
        "document_type": row["document_type"],
        "review_status": row["review_status"],
        "review_note": row["review_note"],
        "reviewed_by": row["reviewed_by"],
        "reviewed_at": row["reviewed_at"],
        "is_current": True,
    }


def complete(conn: Connection, actor, partner_id) -> dict | None:
    """Explicit, atomic admin completion. Every mandatory requirement is rechecked at completion time."""
    _require_admin(actor)
    partner = _partner_row(conn, partner_id, lock=True)
    if not partner or partner["type"] != "franchise":
        return None
    if partner["onboarding_status"] == "completed":
        return admin_detail(conn, actor, partner_id)
    documents = _documents(conn, partner["id"])
    progress = _progress(partner, documents, _active_territories(conn, partner["id"]))
    if not _documents_ready(documents):
        fail("Cannot complete onboarding: all required documents must be approved.")
    if not progress["eligible"]:
        fail(progress["eligibility_reason"] or "Franchise is not eligible for onboarding.")
    if progress["missing"]:
        fail("Cannot complete onboarding: " + "; ".join(progress["missing"]) + ".")
    if not progress["ready_for_review"]:
        fail("Onboarding is not ready for final review.")

    before = {"onboarding_status": partner["onboarding_status"]}
    after = {"onboarding_status": "completed"}
    run(conn, """update partners set onboarding_status = cast(:s as partner_onboarding_status),
                      onboarding_completed_at = now(), onboarding_completed_by = cast(:u as uuid), updated_at = now()
                 where id = cast(:id as uuid)""",
        s="completed", u=actor.id, id=partner["id"])
    audit(conn, actor, "franchise_onboarding.completed", "partner", partner["id"], before, after)
    return admin_detail(conn, actor, partner_id)
