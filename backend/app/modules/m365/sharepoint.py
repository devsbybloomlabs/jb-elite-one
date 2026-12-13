"""'Save to SharePoint' (P26D): /api/m365/sharepoint. Copies a document into the company's SharePoint site (folder per
module, entity and record), keeps the link on the record, and lists the links. Documents are either an uploaded file
(`kind: file`, `id` = file id; opened with the same rule as downloading it) or rendered on demand (`kind: quotation`)."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core import audit, files
from app.core.auth import current_user
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import can, in_scope
from app.core.settings_store import get_setting
from app.integrations.m365.sharepoint import folder, safe, sharepoint
from app.modules.common import actor

router = APIRouter(prefix="/sharepoint", tags=["m365"])

# record kinds that can be rendered into a document and hold the link: kind -> (collection, module)
RECORDS = {"quotation": ("quotations", "sales")}


def enabled() -> bool:
    return get_setting("SHAREPOINT_ENABLED", "off") == "on" or files.backend() == "sharepoint"


@router.get("/status")
async def status(user: dict = Depends(current_user)):
    return {"enabled": enabled(), "backend": files.backend()}


class SaveIn(BaseModel):
    kind: str
    id: str


async def _render(kind: str, rid: str, user: dict) -> tuple[dict, bytes, str, str, str]:
    """(record, bytes, file name, content type, module) for a document the person may open."""
    if kind == "quotation":
        from app.modules.sales import quote_pdf, terms
        from app.modules.common import get_scoped
        if not await can(user, "sales", "edit"):  # FLOW3-15: saving writes to the company's SharePoint, so it needs edit, not view
            raise HTTPException(403, "You don't have access to save this document")
        qt = await get_scoped("quotations", rid, user, "Quotation")
        return qt, quote_pdf.render(qt, await terms.document(qt)), f"quotation-{qt['number']}.pdf", "application/pdf", "sales"
    raise HTTPException(422, "That kind of document can't be saved to SharePoint")


async def _store(user: dict, *, entity: str, entity_id: str, name: str, data: bytes, ctype: str, module: str) -> dict:
    # FLOW3-15: a stable path per document, so saving again replaces the earlier copy instead of adding another
    path = "/".join([folder(), safe(module), safe(entity), safe(entity_id), safe(name)])
    try:
        return await sharepoint().put(path, data, ctype)
    except Exception as e:
        raise HTTPException(502, f"SharePoint did not accept the file ({str(e)[:120]})")


@router.post("/save")
async def save(body: SaveIn, user: dict = Depends(current_user)):
    if not enabled():
        raise HTTPException(409, "SharePoint is not switched on. Ask an admin (Control Room > Integrations).")
    if body.kind == "file":
        from app.modules.files.router import may_open
        doc = await files.find(body.id)
        meta = doc.get("metadata") or {}
        if not await may_open(user, meta):
            raise HTTPException(403, "You don't have access to this file")
        entity, entity_id, name, module = meta.get("entity") or "file", meta.get("entity_id") or body.id, doc["filename"], meta.get("module")
        existing = meta.get("sp") or meta.get("sharepoint")
        if existing and existing.get("web_url"):
            ref = existing
        else:
            ref = await _store(user, entity=entity, entity_id=entity_id, name=name, data=await files.read(body.id),
                               ctype=meta.get("content_type") or "application/octet-stream", module=module or "files")
            await db["files.files"].update_one({"_id": doc["_id"]}, {"$set": {"metadata.sharepoint": ref}})
        company_id = meta.get("company_id")
    else:
        rec, data, name, ctype, module = await _render(body.kind, body.id, user)
        entity, entity_id, company_id = body.kind, body.id, rec.get("company_id")
        ref = await _store(user, entity=entity, entity_id=entity_id, name=name, data=data, ctype=ctype, module=module)
    row = {"_id": new_id("spl"), "entity": entity, "entity_id": entity_id, "file_id": body.id if body.kind == "file" else None,
           "name": name, "web_url": ref.get("web_url"),
           "item_id": ref.get("item_id"), "drive_id": ref.get("drive_id"), "company_id": company_id, "module": module,
           "saved_by": actor(user), "saved_at": now()}
    # the earlier link to this same document is replaced (same path, so SharePoint holds one copy)
    await db.sharepoint_links.delete_many({"entity": entity, "entity_id": entity_id, "name": name})
    await db.sharepoint_links.insert_one(row)
    if entity in RECORDS:  # the link on the record itself
        await db[RECORDS[entity][0]].update_one({"_id": entity_id}, {"$pull": {"sharepoint": {"name": name}}})
        await db[RECORDS[entity][0]].update_one({"_id": entity_id}, {"$push": {"sharepoint": {
            "name": name, "url": row["web_url"], "saved_at": row["saved_at"], "saved_by": row["saved_by"]}}})
    await audit.log(user, "sharepoint.saved", entity, entity_id, after={"name": name, "url": row["web_url"]}, company_id=company_id)
    return {"id": row["_id"], "name": name, "url": row["web_url"], "saved_at": row["saved_at"]}


@router.get("/links")
async def links(entity: str, entity_id: str, user: dict = Depends(current_user)):
    rows = [r async for r in db.sharepoint_links.find({"entity": entity, "entity_id": entity_id}).sort("saved_at", -1).limit(50)]
    module = RECORDS.get(entity, (None, None))[1] or (rows[0].get("module") if rows else None)
    if rows and (not module or not await can(user, module, "view") or not in_scope(user, rows[0])):
        raise HTTPException(403, "You don't have access to these links")
    # P27 (SEC3-15): a link to an uploaded file is listed only to people who may open that file (receipts: the uploader, approvers
    # and finance), not to everyone who can view the record. Links saved before this kept no file id: those of personal file
    # kinds are hidden from everyone but their saver.
    from app.modules.files.router import OWN_ROUTE, PERSONAL, may_open
    keep = []
    for r in rows:
        if r.get("file_id"):
            try:
                if not await may_open(user, (await files.find(r["file_id"])).get("metadata") or {}):
                    continue
            except HTTPException:
                continue
        elif (r["entity"] in PERSONAL or r["entity"] in OWN_ROUTE) and (r.get("saved_by") or {}).get("id") != user["_id"]:
            continue
        keep.append(r)
    rows = keep
    return {"items": [{"id": r["_id"], "name": r["name"], "url": r["web_url"], "saved_at": r["saved_at"],
                       "saved_by": (r.get("saved_by") or {}).get("name")} for r in rows]}
