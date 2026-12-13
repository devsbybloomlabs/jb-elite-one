from fastapi import APIRouter, Depends, HTTPException, Response

from app.core import audit, files
from app.core.rbac import can, in_scope
from app.core.auth import current_user

router = APIRouter(prefix="/files", tags=["files"])

# Personal files: the uploader, and people who sign off in that area, may open them; not every colleague with view.
PERSONAL = {"expense_receipt", "attendance", "visit"}


async def may_open(user: dict, meta: dict) -> bool:
    module = meta.get("module", "admin")
    if not await can(user, module, "view") or not in_scope(user, meta):
        return False
    if meta.get("entity") not in PERSONAL or (meta.get("uploaded_by") or {}).get("id") == user["_id"]:
        return True
    if await can(user, module, "approve") or await can(user, "approvals", "approve"):
        return True
    return meta.get("entity") == "expense_receipt" and await can(user, "finance", "view")


@router.get("/{file_id}")
async def download(file_id: str, user: dict = Depends(current_user)):
    doc = await files.find(file_id)
    meta = doc.get("metadata") or {}
    if not await may_open(user, meta):
        raise HTTPException(403, "You don't have access to this file")
    body = await files.read(file_id)
    await audit.log(user, "file.downloaded", meta.get("entity", "file"), meta.get("entity_id"), meta={"file_id": file_id})
    media, headers = files.serve_headers(doc.get("filename"), meta.get("content_type"))
    return Response(body, media_type=media, headers=headers)
