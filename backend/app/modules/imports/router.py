from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel

from app.core import audit, jobs, files
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import can, require
from app.importers.engine import read_rows, template, validate
from app.importers.schemas import ENTITIES
from app.integrations.existing_data import SOURCES
from app.modules.common import out

router = APIRouter(prefix="/import", tags=["import"])
MAX_BYTES = 15 * 1024 * 1024
# P28 (SEC4-10): an import needs the owning module's own right as well as Control Room, so a delegated admin cannot
# write pay data or prices; the sensitive ones are audited row by row.
ENTITY_MODULE = {"customers": "sales", "contacts": "sales", "equipment": "service", "suppliers": "purchasing",
                 "inventory": "inventory", "price_lists": "sales", "employees": "hr"}
AUDITED_ROWS = {"employees", "price_lists"}


async def sync_job():
    done = {}
    for src in SOURCES.values():
        for ent_name in src.entities:
            entity = ENTITIES[ent_name]
            last = await db.import_batches.find_one({"entity": ent_name, "source": src.name}, sort=[("created_at", -1)])
            rows = await src.fetch(ent_name, last["created_at"] if last else None)
            if rows:
                report = await validate(entity, rows)
                bid = await _store_batch(entity, report, f"sync:{src.name}", None, source=src.name)
                done[f"{src.name}:{ent_name}"] = await _commit(bid, "upsert", None)
    return done or {"sources": 0}


jobs.register("existing_data_sync", sync_job, description="Sync data from JB Elite's current systems (INT-03)",
              hour=2, minute=0)


async def _needs_module(user: dict, entity_name: str, action: str):
    module = ENTITY_MODULE.get(entity_name, "admin")
    if not await can(user, module, action):
        raise HTTPException(403, f"Importing {entity_name} also needs {action} access to {module}")


def _entity(name: str):
    if name not in ENTITIES:
        raise HTTPException(404, "Unknown import type")
    return ENTITIES[name]


@router.get("/entities")
async def entities(user: dict = Depends(require("admin", "view"))):
    return {"items": [{"name": e.name, "label": e.label, "key": e.key,
                       "fields": [{"name": f.name, "label": f.label, "type": f.type, "required": f.required} for f in e.fields]}
                      for e in ENTITIES.values()]}


@router.get("/{name}/template")
async def get_template(name: str, user: dict = Depends(require("admin", "view"))):
    e = _entity(name)
    return Response(template(e), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="jbelite-import-{e.name}.xlsx"'})


async def _store_batch(entity, report, filename, user, source="upload") -> str:
    bid = new_id("imp")
    await db.import_batches.insert_one({
        "_id": bid, "entity": entity.name, "filename": filename, "source": source, "status": "validated",
        "created_by": user["_id"] if user else "system", "created_at": now(),
        "summary": {k: report[k] for k in ("total", "valid", "invalid", "existing", "new")},
        "errors": report["errors"][:1000], "rows": report["rows"],
    })
    return bid


@router.post("/{name}/validate")
async def validate_file(name: str, file: UploadFile = File(...), user: dict = Depends(require("admin", "create"))):
    e = _entity(name)
    await _needs_module(user, name, "create")
    content = await files.read_capped(file)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "File is larger than 15 MB")
    if not file.filename.lower().endswith((".xlsx", ".csv")):
        raise HTTPException(400, "Upload an .xlsx or .csv file")
    try:
        rows = read_rows(file.filename, content)
        report = await validate(e, rows)
    except ValueError as err:
        raise HTTPException(400, str(err))
    except Exception:
        raise HTTPException(400, "Couldn't read that file. Use the template.")
    bid = await _store_batch(e, report, file.filename, user)
    await audit.log(user, "import.validated", "import_batch", bid, meta={"entity": name, **{k: report[k] for k in ("total", "valid", "invalid")}})
    return {"batch_id": bid, **{k: report[k] for k in ("total", "valid", "invalid", "existing", "new")},
            "errors": report["errors"][:500], "preview": [{k: v for k, v in r.items() if not k.startswith("_")} for r in report["rows"][:20]]}


async def _commit(bid: str, mode: str, user: dict | None) -> dict:
    batch = await db.import_batches.find_one({"_id": bid})
    if not batch:
        raise HTTPException(404, "Batch not found")
    if user is not None:
        if "super_admin" not in (user.get("role_ids") or []) and batch.get("created_by") != user["_id"]:
            raise HTTPException(403, "Only the person who uploaded a batch can commit it")
        await _needs_module(user, batch["entity"], "edit" if mode == "upsert" else "create")
        companies = user.get("company_ids") or []
        if "*" not in companies and any(r.get("company_id") and r["company_id"] not in companies for r in batch.get("rows") or []):
            raise HTTPException(403, "The file has rows for companies you do not have access to")
    # claim the batch with one conditional update, so two parallel commits cannot both insert the rows
    claimed = await db.import_batches.find_one_and_update({"_id": bid, "status": "validated"},
                                                          {"$set": {"status": "committing", "committing_at": now()}})
    if not claimed:
        raise HTTPException(409, f"Batch is {batch['status']}")
    batch = claimed
    entity = ENTITIES[batch["entity"]]
    inserted = updated = skipped = 0
    t = now()
    try:
        for r in batch["rows"]:
            doc = {k: v for k, v in r.items() if not k.startswith("_")}
            key = {k: doc[k] for k in entity.key}
            if r.get("_exists"):
                if mode == "insert_only":
                    skipped += 1
                    continue
                before = await db[entity.collection].find_one(key) if entity.name in AUDITED_ROWS else None
                await db[entity.collection].update_one(key, {"$set": {**doc, "updated_at": t, "last_import_batch": bid}})
                updated += 1
                if before is not None:
                    changed = {k: v for k, v in doc.items() if before.get(k) != v}
                    await audit.log(user, "import.row_updated", entity.name, str(before["_id"]),
                                    before={k: before.get(k) for k in changed}, after=changed,
                                    meta={"batch": bid, "key": key})
            else:
                await db[entity.collection].insert_one({"_id": new_id(entity.name[:3]), **doc, "created_at": t,
                                                        "import_batch_id": bid})
                inserted += 1
    except Exception:
        await db.import_batches.update_one({"_id": bid, "status": "committing"}, {"$set": {"status": "failed_partway"}})
        raise
    result = {"inserted": inserted, "updated": updated, "skipped": skipped}
    await db.import_batches.update_one({"_id": bid}, {"$set": {"status": "committed", "committed_at": t, "mode": mode,
                                                               "result": result}, "$unset": {"rows": ""}})
    await audit.log(user, "import.committed", "import_batch", bid, meta={"entity": entity.name, "mode": mode, **result})
    return result


class CommitIn(BaseModel):
    mode: str = "insert_only"  # insert_only | upsert


@router.post("/batches/{bid}/commit")
async def commit(bid: str, body: CommitIn, user: dict = Depends(require("admin", "create"))):
    if body.mode not in ("insert_only", "upsert"):
        raise HTTPException(400, "mode must be insert_only or upsert")
    return await _commit(bid, body.mode, user)


@router.post("/batches/{bid}/rollback")
async def rollback(bid: str, user: dict = Depends(require("admin", "delete"))):
    batch = await db.import_batches.find_one({"_id": bid})
    if not batch or batch["status"] != "committed":
        raise HTTPException(409, "Only committed batches can be rolled back")
    entity = ENTITIES[batch["entity"]]
    r = await db[entity.collection].delete_many({"import_batch_id": bid})
    await db.import_batches.update_one({"_id": bid}, {"$set": {"status": "rolled_back", "rolled_back_at": now()}})
    await audit.log(user, "import.rolled_back", "import_batch", bid, meta={"deleted": r.deleted_count},
                    reason="Updates to existing records are not reverted")
    return {"deleted": r.deleted_count}


@router.get("/batches")
async def batches(user: dict = Depends(require("admin", "view"))):
    items = [out(b) async for b in
             db.import_batches.find({}, {"rows": 0, "errors": 0}).sort("created_at", -1).limit(100)]
    return {"items": items}
