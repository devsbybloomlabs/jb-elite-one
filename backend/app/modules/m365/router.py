"""/api/m365: the signed-in person's Microsoft link and options (P26D), plus Outlook, SharePoint and Teams routes
(added by the modules that own them)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import audit
from app.core.auth import current_user
from app.core.db import db
from app.integrations import m365
from app.integrations.m365 import oidc
from app.modules.m365 import links

router = APIRouter(prefix="/m365", tags=["m365"])


class OptionsIn(BaseModel):
    calendar_sync: bool | None = None
    send_as_me: bool | None = None
    teams_brief: bool | None = None


@router.get("/me")
async def my_microsoft(user: dict = Depends(current_user)):
    """Account > Settings > Linked Microsoft account: link state, options, and which pieces the admin switched on."""
    return {**links.public(await links.for_user(user["_id"])), "mode": m365.mode(), "sso": oidc.enabled()}


@router.patch("/me")
async def set_options(body: OptionsIn, user: dict = Depends(current_user)):
    from fastapi import HTTPException
    link = await links.for_user(user["_id"])
    if not link:
        raise HTTPException(409, "Link your Microsoft account first")
    sets = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if sets:
        await db.m365_links.update_one({"_id": user["_id"]}, {"$set": sets})
        await audit.log(user, "m365.options", "user", user["_id"], after=sets)
    return links.public(await links.for_user(user["_id"]))


@router.delete("/link")
async def unlink(user: dict = Depends(current_user)):
    removed = await links.unlink(user["_id"])
    if removed:
        await audit.log(user, "auth.microsoft_unlinked", "user", user["_id"])
    return links.public(None)
