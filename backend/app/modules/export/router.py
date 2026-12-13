import inspect

from fastapi import APIRouter, Depends, HTTPException, Response

from app.core import audit
from app.core.dates import local_today
from app.core.db import db
from app.core.export import DATASETS, Dataset, register, to_csv, to_xlsx
from app.core.rbac import can, module_enabled, scope_filter
from app.core.auth import current_user

register(Dataset("users", "Users", "users", "admin",
                 [("email", "Email"), ("name", "Name"), ("role_ids", "Roles"), ("company_ids", "Companies"),
                  ("department", "Department"), ("active", "Active"), ("mfa_enabled", "MFA"), ("last_login_at", "Last login", "date")],
                 sort=[("name", 1)]))
register(Dataset("audit_log", "Audit trail", "audit_log", "admin",
                 [("at", "When", "date"), ("actor.type", "Actor type"), ("actor.name", "Who"), ("action", "What"),
                  ("entity", "Entity"), ("entity_id", "Entity ID"), ("reason", "Why"), ("changes", "Changes")],
                 sort=[("at", -1)], base_filter={"kind": "event"}))
register(Dataset("fx_rates", "BSP reference rates", "fx_rates", "finance",
                 [("date", "Date"), ("currency", "Currency"), ("php_per_unit", "PHP per unit"), ("source", "Source")],
                 sort=[("date", -1), ("currency", 1)]))
async def _approvals_involved(user: dict) -> dict:
    """P25 (SEC-B2-11): the same audience as GET /approvals/{id}: the requester, the roles on the chain, and leads."""
    roles = user.get("role_ids") or []
    if set(roles) & {"ceo", "super_admin"} or await can(user, "approvals", "approve"):
        return {}
    return {"$or": [{"requester.id": user["_id"]}, {"steps.role": {"$in": roles}}]}


register(Dataset("approvals", "Approvals", "approvals", "approvals",
                 [("created_at", "Requested", "date"), ("doc_type", "Type"), ("title", "Title"), ("amount_minor", "Amount", "money"),
                  ("currency", "Currency"), ("pct", "Discount %"), ("requester.name", "Requested by"), ("status", "Status")],
                 scoped=True, sort=[("created_at", -1)], user_filter=lambda u: _approvals_involved(u)))

router = APIRouter(prefix="/export", tags=["export"])
MAX_ROWS = 100_000


@router.get("")
async def list_datasets(user: dict = Depends(current_user)):
    return {"items": [{"name": d.name, "label": d.label} for d in DATASETS.values() if await can(user, d.module, "export")]}


@router.get("/{name}")
async def export(name: str, format: str = "csv", user: dict = Depends(current_user)):
    ds = DATASETS.get(name)
    if not ds:
        raise HTTPException(404, "Unknown dataset")
    if not await module_enabled(ds.module):
        raise HTTPException(403, "This part of the system is switched off")
    if not await can(user, ds.module, "export"):
        raise HTTPException(403, f"You don't have export access to {ds.module}")
    if format not in ("csv", "xlsx"):
        raise HTTPException(400, "format must be csv or xlsx")
    narrow = ds.user_filter(user) if ds.user_filter else {}
    if inspect.isawaitable(narrow):
        narrow = await narrow
    q = {**ds.base_filter, **(scope_filter(user) if ds.scoped else {}), **narrow}
    rows = await db[ds.collection].find(q).sort(ds.sort).limit(MAX_ROWS).to_list(MAX_ROWS)
    await audit.log(user, "data.exported", "export", name, meta={"format": format, "rows": len(rows)})
    fname = f"jbelite-{name}-{local_today().isoformat()}.{format}"
    if format == "csv":
        body, mime = to_csv(rows, ds.columns), "text/csv; charset=utf-8"
    else:
        body, mime = to_xlsx(rows, ds.columns, ds.label), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{fname}"'})
