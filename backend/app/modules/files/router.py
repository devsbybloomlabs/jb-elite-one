from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response

from app.core import audit, files
from app.core.rbac import can, in_scope
from app.modules.auth.deps import current_user

router = APIRouter(prefix="/files", tags=["files"])


@router.get("/{file_id}")
async def download(file_id: str, user: dict = Depends(current_user)):
    doc = await files.find(file_id)
    meta = doc.get("metadata") or {}
    if not await can(user, meta.get("module", "admin"), "view") or not in_scope(user, meta):
        raise HTTPException(403, "You don't have access to this file")
    body = await files.read(file_id)
    await audit.log(user, "file.downloaded", meta.get("entity", "file"), meta.get("entity_id"), meta={"file_id": file_id})
    name = quote(doc.get("filename") or "file")
    return Response(body, media_type=meta.get("content_type", "application/octet-stream"),
                    headers={"Content-Disposition": f"inline; filename*=UTF-8''{name}"})
