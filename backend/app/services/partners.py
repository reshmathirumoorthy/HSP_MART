"""Partner network: onboarding & KYC, lead attribution (90-day protection), contracts, commission ledger."""
import re
import secrets
from datetime import datetime, timedelta, timezone
from .dateutil_shim import add_months
from sqlalchemy import Connection
from ..audit import audit
from ..config import settings
from ..db import all_, one, run
from ..errors import fail
from .common import FINANCE, FREE_MAIL, STAFF_ROLES, is_email, is_uuid, partner_for_user, upsert_customer
from . import territories
from .ledger import append_ledger, latest_ledger

AGREEMENT_VERSION = "HSP-PA-2026.1"
LEAD_PROTECTION_DAYS = 90
DEFAULT_COMMISSION_BPS = 1000
FRANCHISE_SERVICE_FEE_BPS = 200
ROLE_FOR = {"associate": "associate", "franchise": "franchise", "enterprise": "enterprise_partner", "reseller": "reseller"}
# Only plain customer/applicant accounts are auto-promoted on KYC verification.
# Staff, supplier, and existing partner roles are never overwritten here.
PROMOTABLE_APPLICANT_ROLES = {"customer"}
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PARTNER_TYPES = ("associate", "franchise", "reseller")


def return_window_days() -> int:
    return int(settings().return_window_days)


def _norm_gstin_input(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def _gstin_status_for(type: str, gstin: str) -> str:
    if type != "reseller":
        return "not_required"
    return "pending_verification" if gstin else "missing"


def apply_as_partner(conn: Connection, user, *, type: str, city: str, state: str, pan: str, ifsc: str,
                     account_last4: str, gstin: str = "", accept_agreement: bool,
                     applicant_kind: str = "individual", business_name: str = "", contact_email: str = "",
                     contact_phone: str = "", business_address: str = ""):
    if partner_for_user(conn, user.id):
        fail("You have already applied.")
    if not accept_agreement:
        fail("You must accept the partner agreement.")
    pan, ifsc = pan.strip().upper(), ifsc.strip().upper()
    gstin = _norm_gstin_input(gstin)
    applicant_kind = "business" if str(applicant_kind or "").strip().lower() == "business" else "individual"
    business_name = " ".join(str(business_name or "").split())[:200]
    contact_email = str(contact_email or "").strip().lower()
    contact_phone = re.sub(r"\D", "", str(contact_phone or ""))
    business_address = " ".join(str(business_address or "").split())[:500]
    if not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", pan):
        fail("Enter a valid PAN (e.g. ABCDE1234F).")
    if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", ifsc):
        fail("Enter a valid IFSC code.")
    if not re.fullmatch(r"\d{4}", account_last4.strip()):
        fail("Enter the last 4 digits of your bank account.")
    if not city.strip():
        fail("City is required.")
    type = type if type in PARTNER_TYPES else "associate"
    if type == "reseller":
        if not gstin:
            fail("GSTIN is required for reseller partners.")
        if not GSTIN_RE.fullmatch(gstin):
            fail("Enter a valid GSTIN for reseller partner registration.")
        if not business_name:
            fail("Business name is required for reseller partners.")
        if not contact_email or not is_email(contact_email):
            fail("A valid business email is required for reseller partners.")
        if not re.fullmatch(r"\d{10,15}", contact_phone):
            fail("A valid business phone is required for reseller partners.")
        if not business_address:
            fail("Business address is required for reseller partners.")
    elif gstin and not GSTIN_RE.fullmatch(gstin):
        fail("Enter a valid GSTIN or leave it blank.")
    # Business referral applicants can provide business details; validate when supplied.
    if applicant_kind == "business" and type == "associate":
        if not business_name:
            fail("Business name is required for business referral applicants.")
        if not contact_email or not is_email(contact_email):
            fail("A valid business email is required for business referral applicants.")
        if not re.fullmatch(r"\d{10,15}", contact_phone):
            fail("A valid business phone is required for business referral applicants.")
        if not business_address:
            fail("Business address is required for business referral applicants.")
    else:
        if contact_email and not is_email(contact_email):
            fail("Enter a valid business email.")
        if contact_phone and not re.fullmatch(r"\d{10,15}", contact_phone):
            fail("Enter a valid business phone.")
    gstin_status = _gstin_status_for(type, gstin)
    prefix = {"franchise": "F", "reseller": "R", "associate": "A"}[type]
    code = f"HSP-{prefix}-{secrets.token_hex(3).upper()}"
    p = one(conn, """insert into partners (user_id, code, type, status, city, state, pan, gstin, gstin_verification_status,
                         bank_ifsc, bank_account_last4, agreement_version, agreement_accepted_at, commission_bps, service_fee_bps,
                         business_name, contact_email, contact_phone, business_address)
                     values (cast(:u as uuid), :code, :t, 'kyc_pending', :city, :state, :pan, :gstin, :gs,
                             :ifsc, :l4, :av, now(), :cb, :sf,
                             :bn, :ce, :cp, :ba)
                     returning id::text, code, type::text as type""",
            u=user.id, code=code, t=type, city=city.strip(), state=state.strip() or None, pan=pan,
            gstin=gstin or None, gs=gstin_status, ifsc=ifsc, l4=account_last4.strip(), av=AGREEMENT_VERSION,
            cb=DEFAULT_COMMISSION_BPS, sf=FRANCHISE_SERVICE_FEE_BPS if type == "franchise" else 0,
            bn=business_name or None, ce=contact_email or None, cp=contact_phone or None, ba=business_address or None)
    audit(conn, user, "partner.apply", "partner", p["id"], None,
          {"type": p["type"], "code": p["code"], "agreement": AGREEMENT_VERSION, "gstinStatus": gstin_status,
           "applicantKind": applicant_kind, "hasBusinessDetails": bool(business_name or contact_email or contact_phone or business_address)})
    return p


def _partner(conn, partner_id, lock=False):
    if not is_uuid(partner_id):
        return None
    return one(conn, f"select * from partners where id = :id {'for update' if lock else ''}", id=partner_id)


FRANCHISE_APPLICATION_COLUMNS = """p.id::text as id, p.code, p.status::text as status, p.city, p.state,
                                          p.pan, p.gstin, p.bank_ifsc, p.bank_account_last4,
                                          p.agreement_version, p.agreement_accepted_at, p.kyc_verified_at,
                                          p.rejection_reason, p.rejected_at, p.created_at,
                                          p.commission_bps, p.service_fee_bps, p.security_deposit_paise,
                                          p.user_id::text as user_id, u.name, u.email, u.phone"""


def list_franchise_applications(conn: Connection) -> dict:
    """Admin/finance queue for city franchise applications and their current account status."""
    rows = all_(conn, f"""select {FRANCHISE_APPLICATION_COLUMNS}
                          from partners p join users u on u.id = p.user_id
                          where p.type = 'franchise' order by p.created_at desc""")
    counts = {
        "total": len(rows),
        "pending": sum(r["status"] in ("applied", "kyc_pending") for r in rows),
        "active": sum(r["status"] == "active" for r in rows),
        "rejected": sum(r["status"] == "rejected" for r in rows),
        "suspended": sum(r["status"] == "suspended" for r in rows),
    }
    return {"applications": rows, "counts": counts}


def franchise_application(conn: Connection, partner_id: str) -> dict | None:
    if not is_uuid(partner_id):
        return None
    return one(conn, f"""select {FRANCHISE_APPLICATION_COLUMNS}
                         from partners p join users u on u.id = p.user_id
                         where p.id = cast(:id as uuid) and p.type = 'franchise'""", id=partner_id)


def reject_franchise_application(conn: Connection, actor, partner_id: str, reason: str) -> dict | None:
    """Reject an unreviewed franchise application without promoting the applicant's login role."""
    if not actor or actor.role not in FINANCE:
        fail("Only admin or finance can review franchise applications.")
    clean = " ".join(str(reason or "").split())
    if not clean:
        fail("A rejection reason is required.")
    p = _partner(conn, partner_id, lock=True)
    if not p or p["type"] != "franchise":
        return None
    if p["status"] not in ("applied", "kyc_pending"):
        fail("Only a pending franchise application can be rejected.")
    run(conn, """update partners set status = 'rejected', rejection_reason = :reason,
                      rejected_at = now(), updated_at = now()
                 where id = cast(:id as uuid)""", reason=clean, id=p["id"])
    audit(conn, actor, "partner.application_rejected", "partner", p["id"],
          {"status": p["status"]}, {"status": "rejected", "reason": clean})
    return franchise_application(conn, str(p["id"]))


def verify_partner(conn: Connection, actor, partner_id: str):
    if actor.role not in FINANCE:
        fail("Only admin or finance can verify KYC.")
    p = _partner(conn, partner_id, lock=True) or fail("Partner not found.")
    if p["status"] != "kyc_pending":
        fail("Partner is not awaiting KYC.")
    if str(p["user_id"]) == str(actor.id):
        fail("You cannot verify your own partner application.")
    if p["type"] == "reseller":
        gstin = _norm_gstin_input(p.get("gstin"))
        gst_status = str(p.get("gstin_verification_status") or _gstin_status_for("reseller", gstin))
        if not gstin:
            fail("Reseller GSTIN is required before activation.")
        if gst_status != "verified" or not p.get("gstin_verified_at"):
            fail("Reseller GSTIN must be verified before activation/eligibility.")
    role = ROLE_FOR[p["type"]]
    run(conn, "update partners set status = 'active', kyc_verified_at = now() where id = :id", id=p["id"])
    u = one(conn, "select id::text as id, role::text as role from users where id = cast(:u as uuid) for update", u=p["user_id"])
    role_changed = False
    if u and u["role"] not in STAFF_ROLES and u["role"] in PROMOTABLE_APPLICANT_ROLES and u["role"] != role:
        run(conn, "update users set role = cast(:r as role), updated_at = now() where id = cast(:u as uuid)", r=role, u=p["user_id"])
        audit(conn, actor, "user.role_changed", "user", str(p["user_id"]), {"role": u["role"]}, {"role": role, "source": "partner.kyc_verified", "partnerId": str(p["id"])})
        role_changed = True
    audit(conn, actor, "partner.kyc_verified", "partner", p["id"], {"status": p["status"]},
          {"status": "active", "role": role, "roleChanged": role_changed})


def review_reseller_gstin(conn: Connection, actor, partner_id: str, *, approve: bool, note: str = "", evidence: str = "", checked_authoritative_source: bool = False):
    if actor.role not in FINANCE:
        fail("Only admin or finance can review reseller GSTIN.")
    p = _partner(conn, partner_id, lock=True) or fail("Partner not found.")
    if p["type"] != "reseller":
        fail("GSTIN verification review applies only to reseller partners.")
    if str(p["user_id"]) == str(actor.id):
        fail("You cannot review your own GSTIN verification.")
    gstin = _norm_gstin_input(p.get("gstin"))
    if not gstin:
        fail("Reseller GSTIN is required before verification.")
    if not GSTIN_RE.fullmatch(gstin):
        fail("Reseller GSTIN is invalid.")
    clean_note = " ".join(str(note or "").split())[:500]
    clean_evidence = " ".join(str(evidence or "").split())[:500]
    if approve:
        if not checked_authoritative_source:
            fail("Confirm that the GSTIN was checked against an authoritative GST source before approving.")
        if not clean_evidence:
            fail("Evidence/reference is required for GSTIN verification (e.g. GST portal reference/screenshot note).")
        if str(p.get("gstin_verification_status") or "") == "verified" and p.get("gstin_verified_at"):
            return {"status": "verified", "alreadyDecided": True}
        review_note = f"{clean_note} Evidence: {clean_evidence}".strip()[:500]
        run(conn, """update partners set gstin_verification_status = 'verified', gstin_verified_at = now(),
                          gstin_verified_by = cast(:u as uuid), gstin_verification_note = :n, updated_at = now()
                     where id = :id""", u=actor.id, n=review_note or "GSTIN verified by admin review.", id=p["id"])
        audit(conn, actor, "partner.gstin_verified", "partner", p["id"],
              {"gstinVerificationStatus": p.get("gstin_verification_status")},
              {"gstinVerificationStatus": "verified", "note": clean_note, "evidence": clean_evidence, "checkedAuthoritativeSource": True})
        return {"status": "verified"}
    if not clean_note:
        fail("A reason is required when rejecting GSTIN verification.")
    run(conn, """update partners set gstin_verification_status = 'rejected', gstin_verified_at = null,
                      gstin_verified_by = cast(:u as uuid), gstin_verification_note = :n, updated_at = now()
                 where id = :id""", u=actor.id, n=clean_note, id=p["id"])
    audit(conn, actor, "partner.gstin_rejected", "partner", p["id"],
          {"gstinVerificationStatus": p.get("gstin_verification_status")},
          {"gstinVerificationStatus": "rejected", "note": clean_note, "evidence": clean_evidence})
    return {"status": "rejected"}


def set_partner_status(conn: Connection, actor, partner_id: str, status: str):
    if actor.role != "hsp_admin":
        fail("Only admin can change partner status.")
    if status not in ("suspended", "active"):
        fail("Unknown status.")
    p = _partner(conn, partner_id)
    if not p or not p["kyc_verified_at"]:
        fail("Partner not found or not verified.")
    if status == "active" and p["type"] == "reseller":
        gstin = _norm_gstin_input(p.get("gstin"))
        gst_status = str(p.get("gstin_verification_status") or _gstin_status_for("reseller", gstin))
        if not gstin or gst_status != "verified" or not p.get("gstin_verified_at"):
            fail("Reseller GSTIN must be verified before activation/eligibility.")
    run(conn, "update partners set status = :s where id = :id", s=status, id=p["id"])
    if status == "suspended":
        territories.deactivate_for_partner(conn, partner_id, actor=actor)
    audit(conn, actor, f"partner.{status}", "partner", partner_id, {"status": p["status"]}, {"status": status})


def record_deposit(conn: Connection, actor, partner_id: str, amount_paise: int):
    """Franchise security deposits are a refundable liability, never revenue."""
    if actor.role not in FINANCE:
        fail("Only finance can record deposits.")
    if amount_paise < 0:
        fail("Invalid deposit amount.")
    p = _partner(conn, partner_id) or fail("Partner not found.")
    if p["type"] != "franchise":
        fail("Deposits apply to city franchises only.")
    if p["status"] == "terminated":
        fail("This franchise has been terminated and its deposit settled.")
    if one(conn, "select 1 as x from deposit_settlements where partner_id = :id and status = 'pending'", id=p["id"]):
        fail("A deposit settlement is awaiting approval.")
    run(conn, "update partners set security_deposit_paise = :a where id = :id", a=amount_paise, id=p["id"])
    audit(conn, actor, "partner.deposit_recorded", "partner", partner_id, {"depositPaise": p["security_deposit_paise"]},
          {"depositPaise": amount_paise, "accounting": "liability"})


# ── Self-referral identity matching ──
#
# A partner may buy for themselves, but their own purchase must never earn
# referral commission.  We compare the partner's own identity anchors with the
# customer on the order: login email, business email, mobile, GSTIN, linked
# customer account and (non-public) corporate email domain.  A domain-only
# match is possible for a colleague at the same company, so it is recorded for
# administrative review as well as suppressed from commission.

def _norm_email(v) -> str:
    return str(v or "").strip().lower()


def _norm_phone(v) -> str:
    digits = re.sub(r"\D", "", str(v or ""))
    return digits[-10:] if len(digits) >= 10 else ""


def _norm_gstin(v) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(v or "").upper())


def _email_domain(v) -> str:
    email = _norm_email(v)
    return email.split("@", 1)[1] if "@" in email else ""


def _corporate_domain(v) -> str:
    email = _norm_email(v)
    return "" if not email or FREE_MAIL.search(email) else _email_domain(email)


def _identity_values(values) -> dict:
    emails = {_norm_email(v) for v in values["emails"] if _norm_email(v)}
    phones = {_norm_phone(v) for v in values["phones"] if _norm_phone(v)}
    gstins = {_norm_gstin(v) for v in values["gstins"] if _norm_gstin(v)}
    domains = {_corporate_domain(v) for v in emails if _corporate_domain(v)}
    linked_user = values.get("linked_user")
    return {
        "user_id": str(values["user_id"]) if values.get("user_id") else None,
        "emails": emails,
        "phones": phones,
        "gstins": gstins,
        "domains": domains,
        "linked_user": str(linked_user) if linked_user else None,
    }


def _partner_identity(conn: Connection, partner) -> dict:
    user = one(conn, """select id::text as id, email, phone, gstin
                        from users where id = cast(:u as uuid)""", u=partner["user_id"]) or {}
    identity = _identity_values({
        # Login/registered email, business email, and the identity proof fields
        # held on the partner profile.
        "emails": (user.get("email"), partner.get("contact_email")),
        "phones": (user.get("phone"), partner.get("contact_phone")),
        "gstins": (user.get("gstin"), partner.get("gstin")),
        "user_id": partner["user_id"],
        "linked_user": partner["user_id"],
    })
    identity["login_email"] = _norm_email(user.get("email"))
    identity["business_email"] = _norm_email(partner.get("contact_email"))
    return identity


def _customer_identity(conn: Connection, customer) -> dict:
    user = {}
    if customer.get("user_id"):
        user = one(conn, """select id::text as id, email, phone, gstin
                            from users where id = cast(:u as uuid)""", u=customer["user_id"]) or {}
    return _identity_values({
        "emails": (customer.get("email"), user.get("email")),
        "phones": (customer.get("phone"), user.get("phone")),
        "gstins": (customer.get("gstin"), user.get("gstin")),
        "user_id": customer.get("user_id"),
        "linked_user": customer.get("user_id"),
    })


def eligible_reseller_for_user(conn: Connection, user_id: str):
    """Active, GST-verified reseller partner for this user (eligible for reseller pricing)."""
    if not user_id:
        return None
    p = one(
        conn,
        """select p.*, u.email as login_email, u.phone as login_phone, u.gstin as login_gstin
           from partners p
           join users u on u.id = p.user_id
           where p.user_id = cast(:id as uuid)""",
        id=user_id,
    )
    return p if _is_eligible_reseller_row(p) else None


def eligible_reseller_for_partner(conn: Connection, partner_id: str):
    """Active, GST-verified reseller partner row (eligible for reseller pricing)."""
    if not partner_id:
        return None
    p = one(
        conn,
        """select p.*, u.email as login_email, u.phone as login_phone, u.gstin as login_gstin
           from partners p
           join users u on u.id = p.user_id
           where p.id = cast(:id as uuid)""",
        id=partner_id,
    )
    return p if _is_eligible_reseller_row(p) else None


def _is_eligible_reseller_row(p) -> bool:
    if not p or p["type"] != "reseller" or p["status"] != "active":
        return False
    gstin = _norm_gstin_input(p.get("gstin"))
    return bool(gstin) and str(p.get("gstin_verification_status") or "") == "verified"


def self_referral_verdict(conn: Connection, partner, customer) -> dict:
    """Return the exact identity evidence linking a customer to a partner.

    ``match`` means referral commission must be suppressed.  ``requires_review``
    is set when the only evidence is a shared non-public corporate domain: that
    can be a colleague rather than the partner, so finance should confirm it.
    """
    if not partner or not customer:
        return {"match": False, "requires_review": False, "signals": [], "exact_signals": [],
                "partner_id": None, "customer_id": None}
    p = _partner_identity(conn, partner)
    c = _customer_identity(conn, customer)

    signals = []
    exact = []
    if p["linked_user"] and c["linked_user"] and p["linked_user"] == c["linked_user"]:
        signals.append("linked_account")
        exact.append("linked_account")
    shared_emails = p["emails"] & c["emails"]
    if shared_emails:
        # Distinguish the partner's login email from their business contact email.
        if p.get("login_email") and p["login_email"] in shared_emails:
            signals.append("login_email")
            exact.append("login_email")
        if p.get("business_email") and p["business_email"] in shared_emails:
            signals.append("business_email")
            exact.append("business_email")
    if p["phones"] & c["phones"]:
        signals.append("mobile")
        exact.append("mobile")
    if p["gstins"] & c["gstins"]:
        signals.append("gstin")
        exact.append("gstin")
    if p["domains"] & c["domains"]:
        signals.append("corporate_domain")

    return {
        "match": bool(signals),
        "requires_review": bool(signals) and not exact and "corporate_domain" in signals,
        "signals": signals,
        "exact_signals": exact,
        "partner_id": str(partner["id"]),
        "customer_id": str(customer["id"]),
    }


def self_referral_for_order(conn: Connection, order) -> dict:
    if not order.get("partner_id") or not order.get("customer_id"):
        return {"match": False, "requires_review": False, "signals": [], "exact_signals": [],
                "partner_id": None, "customer_id": None}
    partner = _partner(conn, str(order["partner_id"]))
    customer = one(conn, "select * from customers where id = cast(:id as uuid)", id=order["customer_id"])
    return self_referral_verdict(conn, partner, customer)


# ── Leads & attribution ──

def active_lead_for(conn: Connection, customer_id):
    return one(conn, """select l.id as lead_id, l.protection_expires_at, l.status::text as lead_status,
                               p.id::text as partner_id, p.status::text as partner_status, p.type::text as partner_type,
                               p.commission_bps, p.service_fee_bps
                        from leads l join partners p on p.id = l.partner_id
                        where l.customer_id = :c and l.protection_expires_at > now()
                          and l.status in ('registered','qualified','converted')
                        order by l.created_at desc limit 1""", c=customer_id)


def mark_lead_converted(conn: Connection, customer_id, partner_id):
    """Mark this customer's lead for the attributed partner as converted in the caller's transaction."""
    run(conn, """update leads set status = 'converted'
                 where customer_id = :c and partner_id = :p""", c=customer_id, p=partner_id)


def register_lead(conn: Connection, user, *, name: str, email: str, kind: str, source: str = ""):
    partner = partner_for_user(conn, user.id)
    if not partner or partner["status"] != "active":
        fail("Your partner account is not active.")
    if not is_email(email):
        fail("Enter the customer's email.")
    if not name.strip():
        fail("Enter the customer's name.")
    # Serialise registrations for the same customer so two partners cannot race.
    # Same-email registrations serialize first; the actual dedupe key then serializes
    # organisation-domain registrations that use different email addresses.
    run(conn, "select pg_advisory_xact_lock(hashtext(:e))", e=f"email:{email.strip().lower()}")
    customer = upsert_customer(conn, name=name, email=email, kind="individual" if kind == "individual" else "organisation")
    verdict = self_referral_verdict(conn, partner, customer)
    if verdict["match"] and not verdict["requires_review"]:
        fail("You cannot register your own account as a referral lead.")
    run(conn, "select pg_advisory_xact_lock(hashtext(:d))", d=customer["dedupe_key"])
    if verdict["requires_review"]:
        # A shared corporate domain may be a colleague, not the partner.  Keep
        # the lead, but leave an explicit review flag for finance.
        audit(conn, user, "self_referral.lead_review", "customer", customer["id"], None,
              {"partner": partner["code"], "signals": verdict["signals"]})
    if customer["is_national_key_account"]:
        fail("This is an HSP national key account and cannot be registered as a lead.")
    for c in all_(conn, "select id from customers where dedupe_key = :d", d=customer["dedupe_key"]):
        existing = active_lead_for(conn, c["id"])
        if existing:
            if existing["partner_id"] == str(partner["id"]):
                fail("You have already registered this customer.")
            fail(f"This customer is protected by another partner until {existing['protection_expires_at'].strftime('%d/%m/%Y')}.")
    lead = one(conn, """insert into leads (customer_id, partner_id, source, protection_expires_at)
                        values (:c, :p, :s, now() + make_interval(days => :d)) returning id::text""",
               c=customer["id"], p=partner["id"], s=source or None, d=LEAD_PROTECTION_DAYS)
    audit(conn, user, "lead.register", "lead", lead["id"], None, {"customer": customer["email"], "partner": partner["code"]})
    return lead


def active_contract_for(conn: Connection, customer_id):
    return one(conn, """select ac.id::text, ac.renewal_commission_bps, p.id::text as partner_id,
                               p.status::text as partner_status, p.type::text as partner_type
                        from account_contracts ac join partners p on p.id = ac.partner_id
                        where ac.customer_id = :c and ac.status = 'active' and ac.starts_at <= now() and ac.ends_at > now()
                        order by ac.created_at desc limit 1""", c=customer_id)


def attribution_for(conn: Connection, customer_id) -> dict:
    """One partner per order: protected lead → active contract → direct. Inactive partners earn nothing."""
    lead = active_lead_for(conn, customer_id)
    if lead:
        if lead["partner_status"] == "active":
            ch = lead["partner_type"]
            return {"partner_id": lead["partner_id"], "channel": ch, "basis": "lead", "lead_partner_id": lead["partner_id"],
                    "partner": {"commission_bps": lead["commission_bps"],
                                "service_fee_bps": lead["service_fee_bps"] if ch == "franchise" else 0}}
        return {"partner_id": None, "channel": "direct", "partner": None, "basis": "direct", "lead_partner_id": lead["partner_id"]}
    c = active_contract_for(conn, customer_id)
    if c and c["partner_status"] == "active":
        # Renewal rate replaces acquisition commission; no franchise service fee on renewals.
        return {"partner_id": c["partner_id"], "channel": c["partner_type"], "basis": "contract",
                "lead_partner_id": c["partner_id"],
                "partner": {"commission_bps": c["renewal_commission_bps"], "service_fee_bps": 0}}
    return {"partner_id": None, "channel": "direct", "partner": None, "basis": "direct", "lead_partner_id": None}


def create_contract(conn: Connection, actor, *, customer_email: str, partner_code: str, months: int,
                    renewal_commission_bps: int, reference: str = ""):
    if actor.role not in FINANCE:
        fail("Only admin or finance can record contracts.")
    if not 1 <= months <= 36:
        fail("Contract term must be 1–36 months.")
    if not 0 <= renewal_commission_bps <= DEFAULT_COMMISSION_BPS:
        fail("Renewal commission must be between 0% and 10%.")
    c = one(conn, "select * from customers where email = :e", e=customer_email.strip().lower()) or fail("Customer not found.")
    if c["is_national_key_account"]:
        fail("National key accounts are managed by HSP and cannot carry partner renewal rights.")
    p = one(conn, "select * from partners where code = :c", c=partner_code.strip().upper())
    if not p or p["status"] != "active":
        fail("Partner not found or not active.")
    if not one(conn, "select id from leads where customer_id = :c and partner_id = :p and status = 'converted' limit 1",
               c=c["id"], p=p["id"]):
        fail("Renewal rights need a converted lead from this partner for this customer.")
    run(conn, "select pg_advisory_xact_lock(hashtext(:k))", k=f"contract:{c['id']}")
    if active_contract_for(conn, c["id"]):
        fail("This customer already has an active contract.")
    starts = datetime.now(timezone.utc)
    ends = add_months(starts, months)
    row = one(conn, """insert into account_contracts (customer_id, partner_id, reference, starts_at, ends_at,
                           renewal_commission_bps, created_by)
                       values (:c, :p, :r, :s, :e, :b, cast(:u as uuid)) returning id::text""",
              c=c["id"], p=p["id"], r=reference.strip() or None, s=starts, e=ends, b=renewal_commission_bps, u=actor.id)
    audit(conn, actor, "contract.create", "account_contract", row["id"], None,
          {"customer": c["email"], "partner": p["code"], "endsAt": ends.isoformat(), "renewalCommissionBps": renewal_commission_bps})
    return row


def end_contract(conn: Connection, actor, contract_id: str, reason: str):
    if actor.role not in FINANCE:
        fail("Only admin or finance can end contracts.")
    if len(reason.strip()) < 10:
        fail("Give a reason of at least 10 characters.")
    c = one(conn, "select status from account_contracts where id = :id", id=contract_id) if is_uuid(contract_id) else None
    if not c or c["status"] != "active":
        fail("Contract not found or already ended.")
    run(conn, "update account_contracts set status = 'ended', ended_reason = :r where id = :id", r=reason.strip(), id=contract_id)
    audit(conn, actor, "contract.end", "account_contract", contract_id, {"status": "active"}, {"status": "ended", "reason": reason.strip()})


def flag_key_account(conn: Connection, actor, customer_id: str, on: bool):
    if actor.role != "hsp_admin":
        fail("Only admin can flag national key accounts.")
    if not is_uuid(customer_id):
        fail("Customer not found.")
    run(conn, "update customers set is_national_key_account = :on where id = :id", on=on, id=customer_id)
    audit(conn, actor, "customer.key_account", "customer", customer_id, None, {"isNationalKeyAccount": on})


# ── Commission ledger ──

def accrue_commission(conn: Connection, order, rate_bps: int):
    if not order["partner_id"]:
        return None
    # Referral commission is never payable on the partner's own purchase.  The
    # purchase itself stays valid (and reseller pricing is untouched).  Check
    # even at a zero rate so a self-referral lead is not converted either.
    verdict = self_referral_for_order(conn, order)
    if verdict["match"]:
        exact = bool(verdict.get("exact_signals"))
        ambiguous = bool(verdict.get("requires_review")) and not exact
        action = "commission.self_referral_review" if ambiguous else "commission.self_referral_blocked"
        audit(conn, None, action, "order", order["id"], None,
              {"partnerId": verdict["partner_id"], "customerId": verdict["customer_id"],
               "signals": verdict["signals"], "exactSignals": verdict.get("exact_signals", []),
               "requiresReview": ambiguous})
        if ambiguous and rate_bps > 0:
            existing = latest_ledger(conn, order_id=str(order["id"]))
            if not existing:
                from .pricing import pct
                run(conn, """insert into commission_ledger (partner_id, order_id, rate_bps, eligible_base_paise, amount_paise, status, note)
                             values (:p, :o, :r, :b, :a, 'under_review',
                                     :n)""",
                    p=order["partner_id"], o=order["id"], r=rate_bps, b=order["subtotal_paise"],
                    a=pct(order["subtotal_paise"], rate_bps),
                    n=f"Ambiguous self-referral review: {', '.join(verdict.get('signals', []))}")
        return verdict
    if rate_bps <= 0:
        return None
    existing = latest_ledger(conn, order_id=str(order["id"]))
    if existing:
        return None
    from .pricing import pct
    run(conn, """insert into commission_ledger (partner_id, order_id, rate_bps, eligible_base_paise, amount_paise, status, note)
                 values (:p, :o, :r, :b, :a, 'pending', 'Order confirmed')""",
        p=order["partner_id"], o=order["id"], r=rate_bps, b=order["subtotal_paise"], a=pct(order["subtotal_paise"], rate_bps))
    return None


def adjust_commission_for_credit(conn: Connection, order):
    """A credit note approved after commission was earned adjusts the deduction; if already paid, flag a clawback."""
    from .pricing import pct
    rows = latest_ledger(conn, order_id=str(order["id"]))
    if not rows or rows[0]["status"] in ("pending", "reversed"):
        return None
    cur = rows[0]
    deductions = pct(min(order["credited_taxable_paise"], cur["eligible_base_paise"]), cur["rate_bps"])
    if deductions == cur["deductions_paise"]:
        return None
    if cur["status"] == "paid":
        audit(conn, None, "commission.clawback_required", "commission", cur["id"], {"deductionsPaise": cur["deductions_paise"]},
              {"deductionsPaise": deductions, "partnerId": cur["partner_id"]})
        return "clawback"
    append_ledger(conn, cur, cur["status"], "Adjusted for credit note", deductions=deductions)
    return "adjusted"


def approve_commissions(conn: Connection, actor, partner_id: str) -> int:
    """Earned → Approved once the returns window has passed and partner KYC is verified."""
    if actor.role not in FINANCE:
        fail("Only finance can approve commissions.")
    p = _partner(conn, partner_id)
    if not p or not p["kyc_verified_at"]:
        fail("Partner KYC is not verified.")
    cutoff = datetime.now(timezone.utc) - timedelta(days=return_window_days())
    n = 0
    for e in latest_ledger(conn, partner_id=partner_id):
        if e["status"] != "earned":
            continue
        o = one(conn, "select delivered_at from orders where id = cast(:id as uuid)", id=e["order_id"])
        if not o or not o["delivered_at"] or o["delivered_at"] > cutoff:
            continue
        append_ledger(conn, e, "approved", f"Approved by {actor.role}")
        n += 1
    audit(conn, actor, "commission.approve", "partner", partner_id, None, {"approved": n})
    return n


def ledger_totals(conn: Connection, partner_id: str):
    rows = latest_ledger(conn, partner_id=partner_id)
    totals = {k: 0 for k in ("pending", "earned", "approved", "paid", "reversed", "under_review")}
    for r in rows:
        status = r["status"]
        if status in totals:
            totals[status] += r["amount_paise"] - r["deductions_paise"]
    return totals, rows


def list_self_referral_reviews(conn: Connection, *, status: str | None = None):
    where = ["true"]
    params = {}
    if status:
        if status not in ("under_review", "reversed", "released"):
            fail("Unknown review status.")
        if status == "released":
            where.append("""exists (
                select 1 from commission_ledger rel
                where rel.order_id = cur.order_id
                  and rel.status::text = 'pending'
                  and rel.note ilike '%self-referral review released%'
            )""")
        elif status == "reversed":
            where.append("cur.status::text = 'reversed' and cur.note ilike '%self-referral%'")
        else:
            where.append("cur.status::text = 'under_review'")
    rows = all_(conn, f"""select cur.id::text, cur.partner_id::text, cur.order_id::text, cur.rate_bps,
                                 cur.eligible_base_paise::bigint as eligible_base_paise,
                                 cur.amount_paise::bigint as amount_paise,
                                 cur.deductions_paise::bigint as deductions_paise,
                                 cur.status::text as status, cur.note, cur.created_at,
                                 o.number as order_number, p.code as partner_code, p.type::text as partner_type,
                                 c.name as customer_name, c.email as customer_email,
                                 ae.action as review_action, ae.created_at as reviewed_at,
                                 coalesce(au.name, au.email, ae.actor_id::text) as reviewed_by,
                                 ae.after as review_after
                          from (select distinct on (order_id) *
                                from commission_ledger
                                order by order_id, created_at desc, id desc) cur
                          join orders o on o.id = cur.order_id
                          join partners p on p.id = cur.partner_id
                          join customers c on c.id = o.customer_id
                          left join lateral (
                                select a.action, a.created_at, a.actor_id, a.after
                                from audit_events a
                                where a.entity = 'order' and a.entity_id = o.id::text
                                  and a.action in ('commission.self_referral_confirmed', 'commission.self_referral_released', 'commission.self_referral_review', 'commission.self_referral_blocked')
                                order by a.created_at desc limit 1
                          ) ae on true
                          left join users au on au.id = ae.actor_id
                          where {' and '.join(where)}
                            and (cur.status::text = 'under_review'
                                 or cur.note ilike '%self-referral%'
                                 or exists (select 1 from commission_ledger rel
                                            where rel.order_id = cur.order_id
                                              and rel.note ilike '%self-referral review released%'))
                          order by cur.created_at desc limit 200""", **params)
    return rows


def review_self_referral_commission(conn: Connection, actor, order_id: str, *, decision: str, note: str = ""):
    if actor.role not in FINANCE:
        fail("Only admin or finance can review self-referral commissions.")
    if not is_uuid(order_id):
        fail("Order not found.")
    decision = str(decision or "").strip().lower()
    if decision not in ("confirm_self_referral", "release_commission"):
        fail("Decision must be confirm_self_referral or release_commission.")
    clean_note = " ".join(str(note or "").split())[:500]
    if not clean_note:
        fail("A review reason is required.")
    # Lock order row to serialize concurrent review decisions.
    order = one(conn, """select o.id::text, o.partner_id::text, o.customer_id::text, o.status::text as status,
                                o.subtotal_paise, o.gst_paise, o.freight_paise, o.total_paise,
                                o.paid_paise, o.refunded_paise, o.credited_paise, o.credited_taxable_paise,
                                o.delivered_at
                         from orders o where o.id = cast(:id as uuid) for update""", id=order_id)
    if not order:
        fail("Order not found.")
    cur_rows = all_(conn, """select id::text, partner_id::text, order_id::text, rate_bps,
                                    eligible_base_paise::bigint as eligible_base_paise,
                                    amount_paise::bigint as amount_paise,
                                    deductions_paise::bigint as deductions_paise,
                                    status::text as status, payout_id::text, note
                             from commission_ledger
                             where order_id = cast(:o as uuid)
                             order by created_at desc, id desc limit 1 for update""", o=order_id)
    if not cur_rows:
        fail("Commission not found for this order.")
    cur = cur_rows[0]
    if cur["status"] != "under_review":
        return {"ok": True, "alreadyDecided": True, "status": cur["status"]}
    partner = _partner(conn, str(cur["partner_id"])) if cur.get("partner_id") else None
    if partner and str(partner.get("user_id")) == str(actor.id):
        fail("You cannot review your own commission case.")
    if decision == "confirm_self_referral":
        append_ledger(conn, cur, "reversed", f"Self-referral confirmed by admin: {clean_note}")
        audit(conn, actor, "commission.self_referral_confirmed", "order", order_id,
              {"commissionStatus": "under_review"}, {"commissionStatus": "reversed", "note": clean_note})
        return {"ok": True, "status": "reversed"}
    # Release legitimate commission. It must follow normal flow and never be paid while pending review.
    append_ledger(conn, cur, "pending", f"Self-referral review released: {clean_note or 'legitimate commission'}")
    released = latest_ledger(conn, order_id=order_id)[0]
    audit(conn, actor, "commission.self_referral_released", "order", order_id,
          {"commissionStatus": "under_review"}, {"commissionStatus": "pending", "note": clean_note})
    # If already eligible for earned, move it forward through normal earn rules.
    from .ledger import earn_commission
    earn_commission(conn, order)
    final = latest_ledger(conn, order_id=order_id)[0]
    return {"ok": True, "status": final["status"]}
