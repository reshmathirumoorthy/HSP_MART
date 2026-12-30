"""Read-only franchise operations views.

Every number shown here is derived from existing orders, the append-only commission ledger, payouts and assigned
territories. No commission rate, payout rule or business policy is recalculated here.
"""
from datetime import date

from sqlalchemy import Connection

from ..db import all_, one
from ..errors import fail
from . import territories
from .common import amount_due, is_uuid, net_paid, partner_for_user
from .ledger import latest_ledger
from .partners import ledger_totals

ORDER_STATUSES = ("confirmed", "awaiting_artwork", "production_approved", "po_issued", "dispatched", "delivered",
                  "closed", "cancelled")
COMMISSION_STATUSES = ("pending", "earned", "approved", "paid", "reversed")
MAX_LIMIT = 200

ORDER_FIELDS = """o.id::text as id, o.partner_id::text as partner_id, o.number, o.status::text as status,
                        o.source, o.created_at, o.delivered_at, o.subtotal_paise, o.gst_paise, o.freight_paise,
                        o.total_paise, o.paid_paise, o.refunded_paise, o.credited_paise,
                        c.name as customer, c.email as customer_email, p.code as partner_code,
                        q.channel as channel"""


def for_user(conn: Connection, user):
    """The caller's own franchise. Never accept a partner id from a franchise request."""
    return partner_for_user(conn, user.id)


def _clean(value, field: str, limit: int = 200):
    clean = " ".join(str(value or "").split())
    return clean[:limit] or None


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def parse_date(value, field: str):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        fail(f"{field} must be YYYY-MM-DD.")


def parse_limit(value, default: int = MAX_LIMIT) -> int:
    try:
        n = int(value) if value is not None else default
    except (TypeError, ValueError):
        fail("Invalid limit.")
    return max(1, min(n, MAX_LIMIT))


def parse_status(value, allowed: tuple[str, ...], field: str):
    clean = _clean(value, field, 40)
    if not clean:
        return None
    if clean not in allowed:
        fail(f"Unknown {field}.")
    return clean


def _find_partner(conn: Connection, partner_id):
    if not is_uuid(partner_id):
        fail("Choose a valid franchise.")
    p = one(conn, """select id::text, code, type::text as type, status::text as status, city, state,
                            commission_bps, service_fee_bps, kyc_verified_at
                     from partners where id = cast(:id as uuid) and type = 'franchise'""", id=partner_id)
    if not p:
        fail("Franchise not found.")
    return p


def _find_territory(conn: Connection, territory_id, partner_id: str | None = None):
    if not is_uuid(territory_id):
        fail("Territory not found.")
    t = one(conn, "select id::text, partner_id::text as partner_id from franchise_territories where id = cast(:id as uuid)",
            id=territory_id)
    if not t or (partner_id and t["partner_id"] != partner_id):
        fail("Territory not found.")
    return t


def _scope(conn: Connection, *, partner_id=None, territory_id=None, require_franchise: bool = True):
    """Resolve optional admin filters. A territory narrows the result to its assigned franchise."""
    partner = _find_partner(conn, partner_id) if partner_id else None
    territory = _find_territory(conn, territory_id) if territory_id else None
    if territory and territory["partner_id"]:
        if partner and partner["id"] != territory["partner_id"]:
            fail("Territory belongs to another franchise.")
        partner = _find_partner(conn, territory["partner_id"])
    return partner, territory


def _order_rows(conn: Connection, *, partner_id: str | None = None, territory_id: str | None = None,
                status: str | None = None, date_from=None, date_to=None, search: str | None = None,
                order_number: str | None = None, limit: int | None = None):
    where, params = ["o.partner_id is not null"], {}
    if partner_id:
        where.append("o.partner_id = cast(:partner as uuid)")
        params["partner"] = partner_id
    if territory_id:
        where.append("""exists (select 1 from franchise_territories ft
                               where ft.id = cast(:territory as uuid) and ft.partner_id = o.partner_id)""")
        params["territory"] = territory_id
    if status:
        where.append("o.status::text = cast(:status as text)")
        params["status"] = status
    if date_from:
        where.append("o.created_at >= cast(:date_from as date)")
        params["date_from"] = date_from
    if date_to:
        where.append("o.created_at < cast(:date_to as date) + interval '1 day'")
        params["date_to"] = date_to
    if search:
        where.append("""(o.number ilike :q escape '\\' or c.name ilike :q escape '\\'
                          or c.email ilike :q escape '\\' or p.code ilike :q escape '\\')""")
        params["q"] = _like(search)
    if order_number:
        where.append("lower(o.number) = lower(:order_number)")
        params["order_number"] = order_number
    sql = f"""select {ORDER_FIELDS}
              from orders o join customers c on c.id = o.customer_id
              left join partners p on p.id = o.partner_id
              left join quotations q on q.id = o.quotation_id
              where {' and '.join(where)}
              order by o.created_at desc, o.number desc"""
    if limit is not None:
        sql += " limit :limit"
        params["limit"] = limit
    return all_(conn, sql, **params)


def _metrics(rows: list[dict]) -> dict:
    live = [o for o in rows if o["status"] != "cancelled"]
    status_counts = {s: 0 for s in ORDER_STATUSES}
    for o in rows:
        status_counts[o["status"]] = status_counts.get(o["status"], 0) + 1
    gross = sum(int(o["total_paise"]) for o in live)
    return {
        "orders": len(rows),
        "active_orders": len(live),
        "gross_sales_paise": gross,
        "net_sales_paise": sum(int(o["total_paise"]) - int(o["credited_paise"]) for o in live),
        "collected_paise": sum(net_paid(o) for o in live),
        "outstanding_paise": sum(amount_due(o) - net_paid(o) for o in live),
        "average_order_paise": gross // len(live) if live else 0,
        "status_counts": status_counts,
    }


def _order_meta(conn: Connection, order_ids: list[str]) -> dict:
    if not order_ids:
        return {}
    rows = all_(conn, """select o.id::text as id, o.number, o.status::text as status, o.created_at,
                                c.name as customer, p.code as partner_code
                         from orders o join customers c on c.id = o.customer_id
                         left join partners p on p.id = o.partner_id
                         where o.id = any(cast(:ids as uuid[]))""", ids=order_ids)
    return {r["id"]: r for r in rows}


def _payout_meta(conn: Connection, payout_ids: list[str]) -> dict:
    if not payout_ids:
        return {}
    rows = all_(conn, """select id::text, status::text as status, transfer_reference, created_at
                         from payouts where id = any(cast(:ids as uuid[]))""", ids=payout_ids)
    return {r["id"]: r for r in rows}


def _commission_view(row: dict, meta: dict) -> dict:
    out = dict(row)
    out["net_paise"] = int(row["amount_paise"]) - int(row["deductions_paise"])
    payout = meta.get("payout") or {}
    out["payout_status"] = payout.get("status")
    out["transfer_reference"] = payout.get("transfer_reference")
    out["payout_created_at"] = payout.get("created_at")
    out["order_number"] = meta.get("order", {}).get("number")
    out["order_status"] = meta.get("order", {}).get("status")
    out["customer"] = meta.get("order", {}).get("customer")
    out["partner_code"] = meta.get("order", {}).get("partner_code")
    return out


def _decorate_orders(conn: Connection, rows: list[dict]) -> list[dict]:
    ledger = {r["order_id"]: r for r in latest_ledger(conn, order_ids=[o["id"] for o in rows])}
    out = []
    for o in rows:
        item = dict(o)
        item["net_sales_paise"] = int(o["total_paise"]) - int(o["credited_paise"])
        item["collected_paise"] = net_paid(o)
        item["balance_paise"] = amount_due(o) - net_paid(o)
        l = ledger.get(o["id"])
        item["commission_status"] = l["status"] if l else None
        item["commission_paise"] = (int(l["amount_paise"]) - int(l["deductions_paise"])) if l else 0
        out.append(item)
    return out


def _commission_totals(rows: list[dict]) -> dict:
    totals = {s: 0 for s in COMMISSION_STATUSES}
    for r in rows:
        totals[r["status"]] = totals.get(r["status"], 0) + int(r["amount_paise"]) - int(r["deductions_paise"])
    return totals


def _commission_rows(conn: Connection, rows: list[dict]) -> list[dict]:
    orders = _order_meta(conn, [r["order_id"] for r in rows])
    payouts = _payout_meta(conn, [r["payout_id"] for r in rows if r.get("payout_id")])
    return [_commission_view(r, {"order": orders.get(r["order_id"]), "payout": payouts.get(r.get("payout_id"))})
            for r in rows]


def _own_commission_rows(conn: Connection, partner_id: str, *, status=None, date_from=None, date_to=None,
                         order_number=None) -> list[dict]:
    rows = latest_ledger(conn, partner_id=partner_id)
    if status:
        rows = [r for r in rows if r["status"] == status]
    if date_from:
        rows = [r for r in rows if r["created_at"].date() >= date_from]
    if date_to:
        rows = [r for r in rows if r["created_at"].date() <= date_to]
    if order_number:
        rows = [r for r in rows if str(r["order_id"]) in
                {o["id"] for o in _order_rows(conn, partner_id=partner_id, order_number=order_number)}]
    return rows


def own_overview(conn: Connection, user, *, territory_id=None, date_from=None, date_to=None) -> dict:
    p = for_user(conn, user)
    if not p:
        return {"partner": None, "metrics": _metrics([]), "recent_orders": [], "territories": [],
                "commission_totals": {}, "payouts": []}
    partner_id = str(p["id"])
    territory = _find_territory(conn, territory_id, partner_id) if territory_id else None
    orders = _order_rows(conn, partner_id=partner_id, territory_id=territory["id"] if territory else None,
                         date_from=date_from, date_to=date_to)
    ledger = latest_ledger(conn, partner_id=partner_id)
    payouts = all_(conn, """select id::text, gross_paise, tds_paise, net_paise, status::text as status,
                                   transfer_reference, created_at
                            from payouts where partner_id = cast(:p as uuid) order by created_at desc limit 5""",
                   p=partner_id)
    return {
        "partner": {k: p[k] for k in ("id", "code", "type", "status", "city", "state", "commission_bps",
                                      "service_fee_bps", "kyc_verified_at")},
        "metrics": _metrics(orders),
        "recent_orders": _decorate_orders(conn, orders[:5]),
        "territories": territories.for_partner(conn, partner_id),
        "commission_totals": _commission_totals(ledger),
        "payouts": payouts,
    }


def own_orders(conn: Connection, user, *, status=None, territory_id=None, date_from=None, date_to=None,
               search=None, limit=MAX_LIMIT) -> dict:
    p = for_user(conn, user)
    if not p:
        return {"partner": None, "orders": []}
    partner_id = str(p["id"])
    territory = _find_territory(conn, territory_id, partner_id) if territory_id else None
    rows = _order_rows(conn, partner_id=partner_id, territory_id=territory["id"] if territory else None,
                       status=status, date_from=date_from, date_to=date_to, search=search, limit=parse_limit(limit))
    return {"partner": {"code": p["code"], "status": p["status"]}, "orders": _decorate_orders(conn, rows)}


def own_order_detail(conn: Connection, user, number: str) -> dict | None:
    p = for_user(conn, user)
    if not p:
        return None
    clean = _clean(number, "Order number", 80)
    rows = _order_rows(conn, partner_id=str(p["id"]), order_number=clean, limit=1)
    if not rows:
        return None
    o = rows[0]
    lines = all_(conn, """select l.product_id, pr.sku, pr.name, l.quantity, l.credited_quantity,
                                 l.unit_price_paise, l.gst_rate_bps, l.personalisation is not null as personalised
                          from order_lines l join products pr on pr.id = l.product_id
                          where l.order_id = cast(:id as uuid) order by pr.name""", id=o["id"])
    payments = all_(conn, """select amount_paise, refunded_paise, status::text as status, created_at
                             from payments where order_id = cast(:id as uuid) order by created_at desc""", id=o["id"])
    order = _decorate_orders(conn, [o])[0]
    return {"order": order, "lines": lines, "payments": payments,
            "commission": _commission_rows(conn, latest_ledger(conn, order_id=o["id"]))}


def own_commissions(conn: Connection, user, *, status=None, territory_id=None, date_from=None, date_to=None,
                    order_number=None, limit=MAX_LIMIT) -> dict:
    p = for_user(conn, user)
    if not p:
        return {"partner": None, "totals": {}, "filtered_totals": {}, "rows": []}
    partner_id = str(p["id"])
    territory = _find_territory(conn, territory_id, partner_id) if territory_id else None
    rows = _own_commission_rows(conn, partner_id, status=status, date_from=date_from, date_to=date_to,
                                order_number=order_number)
    if territory:
        ids = {o["id"] for o in _order_rows(conn, partner_id=partner_id, territory_id=territory["id"])}
        rows = [r for r in rows if r["order_id"] in ids]
    return {
        "partner": {"code": p["code"], "status": p["status"]},
        "totals": ledger_totals(conn, partner_id)[0],
        "filtered_totals": _commission_totals(rows),
        "rows": _commission_rows(conn, rows[:parse_limit(limit)]),
    }


def _franchise_ids(conn: Connection) -> list[str]:
    return [r["id"] for r in all_(conn, "select id::text from partners where type = 'franchise' order by code")]


def admin_overview(conn: Connection, *, partner_id=None, territory_id=None, date_from=None, date_to=None,
                   search=None) -> dict:
    partner, territory = _scope(conn, partner_id=partner_id, territory_id=territory_id)
    orders = _order_rows(conn, partner_id=partner["id"] if partner else None,
                         territory_id=territory["id"] if territory else None,
                         date_from=date_from, date_to=date_to, search=search)
    ids = partner_ids = ([partner["id"]] if partner else _franchise_ids(conn))
    ledger = latest_ledger(conn, partner_ids=ids)
    totals = _totals_by_partner(ledger)
    by_partner: dict[str, list[dict]] = {}
    for o in orders:
        by_partner.setdefault(o["partner_id"], []).append(o)
    partners = all_(conn, """select p.id::text, p.code, p.status::text as status, p.city, p.state,
                                    u.name as owner_name, u.email as owner_email
                             from partners p join users u on u.id = p.user_id
                             where p.type = 'franchise' and (cast(:partner as uuid) is null or p.id = cast(:partner as uuid))
                               and (cast(:territory as uuid) is null or exists
                                    (select 1 from franchise_territories t where t.id = cast(:territory as uuid)
                                     and t.partner_id = p.id))
                             order by p.code""",
                    partner=partner["id"] if partner else None, territory=territory["id"] if territory else None)
    rows = []
    for p in partners:
        rows.append({**p, "metrics": _metrics(by_partner.get(p["id"], [])),
                     "commission_totals": totals.get(p["id"], _commission_totals([]))})
    return {"metrics": _metrics(orders), "partners": rows, "partner": partner, "territory": territory}


def _totals_by_partner(rows: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in rows:
        t = out.setdefault(r["partner_id"], _commission_totals([]))
        t[r["status"]] = t.get(r["status"], 0) + int(r["amount_paise"]) - int(r["deductions_paise"])
    return out


def admin_orders(conn: Connection, *, partner_id=None, territory_id=None, status=None, date_from=None,
                 date_to=None, search=None, limit=MAX_LIMIT) -> dict:
    partner, territory = _scope(conn, partner_id=partner_id, territory_id=territory_id)
    rows = _order_rows(conn, partner_id=partner["id"] if partner else None,
                       territory_id=territory["id"] if territory else None, status=status,
                       date_from=date_from, date_to=date_to, search=search, limit=parse_limit(limit))
    return {"orders": _decorate_orders(conn, rows), "partner": partner, "territory": territory}


def admin_commissions(conn: Connection, *, partner_id=None, territory_id=None, status=None, date_from=None,
                      date_to=None, order_number=None, limit=MAX_LIMIT) -> dict:
    partner, territory = _scope(conn, partner_id=partner_id, territory_id=territory_id)
    ids = [partner["id"]] if partner else _franchise_ids(conn)
    rows = latest_ledger(conn, partner_ids=ids)
    if territory:
        order_ids = {o["id"] for o in _order_rows(conn, territory_id=territory["id"])}
        rows = [r for r in rows if r["order_id"] in order_ids]
    if status:
        rows = [r for r in rows if r["status"] == status]
    if date_from:
        rows = [r for r in rows if r["created_at"].date() >= date_from]
    if date_to:
        rows = [r for r in rows if r["created_at"].date() <= date_to]
    if order_number:
        order_ids = {o["id"] for o in _order_rows(conn, order_number=order_number)}
        rows = [r for r in rows if r["order_id"] in order_ids]
    rows.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
    return {"rows": _commission_rows(conn, rows[:parse_limit(limit)]),
            "totals": _commission_totals(rows), "partner": partner, "territory": territory}
