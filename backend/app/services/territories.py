"""Franchise territory management.

Territory rights are non-exclusive under the franchise agreement, so overlapping service areas are allowed. Only
duplicate territory identities are rejected. A row may be unassigned, and a partner may hold several territories.
"""
from sqlalchemy import Connection
from ..audit import audit
from ..db import all_, one, run
from ..errors import fail
from .common import FINANCE, is_uuid

STATUSES = ("active", "inactive")

TERRITORY_COLUMNS = """t.id::text, t.name, t.state, t.district, t.city, t.status::text as status,
                       t.partner_id::text as partner_id, t.created_at, t.updated_at,
                       p.code as partner_code, p.status::text as partner_status, p.type::text as partner_type,
                       p.kyc_verified_at as partner_kyc_verified_at, p.city as partner_city, p.state as partner_state,
                       u.name as partner_name, u.email as partner_email, u.phone as partner_phone"""


def _require_admin(actor):
    if not actor or actor.role not in FINANCE:
        fail("Only admin or finance can manage territories.")


def _status(value: str) -> str:
    clean = (value or "").strip().lower()
    if clean not in STATUSES:
        fail("Unknown territory status.")
    return clean


def _text(value, field: str, limit: int) -> str:
    clean = " ".join((value or "").split())
    if not clean:
        fail(f"{field} is required.")
    if len(clean) > limit:
        fail(f"{field} is too long.")
    return clean


def _fields(name, state, district, city) -> dict[str, str]:
    return {
        "name": _text(name, "Territory name", 120),
        "state": _text(state, "State", 80),
        "district": _text(district, "District", 120),
        "city": _text(city, "City or service area", 120),
    }


def _filter(value):
    clean = (value or "").strip()
    return clean[:200] or None


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _territory(conn: Connection, territory_id, lock: bool = False):
    if not is_uuid(territory_id):
        return None
    return one(conn, f"select * from franchise_territories where id = cast(:id as uuid) {'for update' if lock else ''}",
               id=territory_id)


def _rows(conn: Connection, where: str, **params):
    return all_(conn, f"""select {TERRITORY_COLUMNS}
                          from franchise_territories t
                          left join partners p on p.id = t.partner_id
                          left join users u on u.id = p.user_id
                          where {where} order by t.created_at desc""", **params)


def _ensure_unique(conn: Connection, f: dict[str, str], *, exclude_id=None):
    """Case-insensitive duplicate check; the advisory lock closes the create/edit race window."""
    key = "|".join(f[k].lower() for k in ("state", "district", "city", "name"))
    run(conn, "select pg_advisory_xact_lock(hashtext(:k))", k=key)
    sql = """select 1 from franchise_territories
             where lower(state) = :state and lower(district) = :district
               and lower(city) = :city and lower(name) = :name"""
    params = {k: v.lower() for k, v in f.items()}
    if exclude_id:
        sql += " and id != cast(:exclude as uuid)"
        params["exclude"] = exclude_id
    if one(conn, sql + " limit 1", **params):
        fail("A territory with these details already exists.")


def list_territories(conn: Connection, *, status=None, state=None, district=None, city=None,
                     partner_id=None, search=None):
    where = ["true"]
    params: dict = {}
    if _filter(status):
        where.append("t.status::text = :status")
        params["status"] = _status(status)
    for column, value in (("state", state), ("district", district), ("city", city)):
        clean = _filter(value)
        if clean:
            where.append(f"lower(t.{column}) = lower(:{column})")
            params[column] = clean
    clean_partner = _filter(partner_id)
    if clean_partner:
        if not is_uuid(clean_partner):
            fail("Choose a valid franchise.")
        where.append("t.partner_id = cast(:partner as uuid)")
        params["partner"] = clean_partner
    clean_search = _filter(search)
    if clean_search:
        where.append("""(t.name ilike :q escape '\\' or t.state ilike :q escape '\\'
                         or t.district ilike :q escape '\\' or t.city ilike :q escape '\\'
                         or p.code ilike :q escape '\\' or u.name ilike :q escape '\\')""")
        params["q"] = _like(clean_search)
    return _rows(conn, " and ".join(where), **params)


def detail(conn: Connection, territory_id):
    if not is_uuid(territory_id):
        return None
    rows = _rows(conn, "t.id = cast(:id as uuid)", id=territory_id)
    return rows[0] if rows else None


def for_partner(conn: Connection, partner_id):
    """Only the fields a franchise user is allowed to see about their own territories."""
    if not is_uuid(partner_id):
        return []
    return all_(conn, """select id::text, name, state, district, city, status::text as status, created_at, updated_at
                         from franchise_territories where partner_id = cast(:p as uuid)
                         order by status desc, created_at desc""", p=partner_id)


def create_territory(conn: Connection, actor, *, name, state, district, city, status="inactive"):
    _require_admin(actor)
    f = _fields(name, state, district, city)
    status = _status(status)
    _ensure_unique(conn, f)
    row = one(conn, """insert into franchise_territories (name, state, district, city, status)
                       values (:name, :state, :district, :city, cast(:status as territory_status))
                       returning id::text""", **f, status=status)
    audit(conn, actor, "territory.created", "franchise_territory", row["id"], None, {**f, "status": status})
    return row


def update_territory(conn: Connection, actor, territory_id, *, name, state, district, city):
    _require_admin(actor)
    current = _territory(conn, territory_id, lock=True)
    if not current:
        return None
    f = _fields(name, state, district, city)
    _ensure_unique(conn, f, exclude_id=territory_id)
    run(conn, """update franchise_territories set name = :name, state = :state, district = :district,
                     city = :city, updated_at = now() where id = cast(:id as uuid)""", **f, id=territory_id)
    audit(conn, actor, "territory.updated", "franchise_territory", territory_id,
          {k: current[k] for k in f}, f)
    return detail(conn, territory_id)


def assign_territory(conn: Connection, actor, territory_id, partner_id):
    _require_admin(actor)
    current = _territory(conn, territory_id, lock=True)
    if not current:
        return None
    partner = None
    if partner_id:
        if not is_uuid(partner_id):
            fail("Choose a valid approved franchise.")
        partner = one(conn, "select * from partners where id = cast(:id as uuid) for update", id=partner_id)
        if (not partner or partner["type"] != "franchise" or partner["status"] != "active"
                or not partner["kyc_verified_at"]):
            fail("Only an approved, active franchise can hold a territory.")
    run(conn, "update franchise_territories set partner_id = :partner, updated_at = now() where id = cast(:id as uuid)",
        partner=partner["id"] if partner else None, id=territory_id)
    audit(conn, actor, "territory.assigned" if partner else "territory.unassigned", "franchise_territory", territory_id,
          {"partnerId": current["partner_id"]}, {"partnerId": str(partner["id"]) if partner else None})
    return detail(conn, territory_id)


def set_status(conn: Connection, actor, territory_id, status):
    _require_admin(actor)
    status = _status(status)
    current = _territory(conn, territory_id, lock=True)
    if not current:
        return None
    if status == "active" and current["partner_id"]:
        partner = one(conn, "select status, kyc_verified_at from partners where id = :id", id=current["partner_id"])
        if (not partner or partner["status"] != "active" or not partner["kyc_verified_at"]):
            fail("Assign an approved, active franchise before activating a territory.")
    run(conn, "update franchise_territories set status = cast(:s as territory_status), updated_at = now() where id = cast(:id as uuid)",
        s=status, id=territory_id)
    audit(conn, actor, "territory.status_changed", "franchise_territory", territory_id,
          {"status": current["status"]}, {"status": status})
    return detail(conn, territory_id)


def _table_exists(conn: Connection) -> bool:
    return bool(one(conn, "select to_regclass('public.franchise_territories') as name")["name"])


def deactivate_for_partner(conn: Connection, partner_id, actor=None):
    """Suspension/termination must never leave a live assignment to an ineligible franchise."""
    if not is_uuid(partner_id) or not _table_exists(conn):
        return
    rows = all_(conn, """select id::text from franchise_territories
                         where partner_id = cast(:p as uuid) and status = 'active' for update""", p=partner_id)
    if not rows:
        return
    run(conn, """update franchise_territories set status = 'inactive', updated_at = now()
                 where partner_id = cast(:p as uuid) and status = 'active'""", p=partner_id)
    if actor:
        for row in rows:
            audit(conn, actor, "territory.deactivated_by_partner_status", "franchise_territory", row["id"],
                  {"status": "active"}, {"status": "inactive", "partnerStatus": "inactive"})
