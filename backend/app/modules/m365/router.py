"""/api/m365: the signed-in person's Microsoft link and options (P26D), plus Outlook, SharePoint and Teams routes
(added by the modules that own them)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import audit
from app.core.auth import current_user
from app.core.db import db
from app.integrations import m365
from app.integrations.m365 import oidc
from app.modules.m365 import calendar_sync, links, sharepoint

router = APIRouter(prefix="/m365", tags=["m365"])
from app.modules.m365.sharepoint import router as _sharepoint_router  # noqa: E402

router.include_router(_sharepoint_router)
from app.modules.m365.teams import router as _teams_router  # noqa: E402

router.include_router(_teams_router)


class OptionsIn(BaseModel):
    calendar_sync: bool | None = None
    send_as_me: bool | None = None
    teams_brief: bool | None = None


@router.get("/me")
async def my_microsoft(user: dict = Depends(current_user)):
    """Account > Settings > Linked Microsoft account: link state, options, and which pieces the admin switched on."""
    return {**links.public(await links.for_user(user["_id"])), "mode": m365.mode(), "sso": oidc.enabled(),
            "features": {"calendar": calendar_sync.enabled(), "sharepoint": sharepoint.enabled()}}


@router.patch("/me")
async def set_options(body: OptionsIn, user: dict = Depends(current_user)):
    from fastapi import HTTPException
    link = await links.for_user(user["_id"])
    if not link:
        raise HTTPException(409, "Link your Microsoft account first")
    sets = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if sets.get("calendar_sync") and not calendar_sync.enabled():
        raise HTTPException(409, "Outlook calendar sync is not switched on. Ask an admin (Control Room > Integrations).")
    if sets:
        await db.m365_links.update_one({"_id": user["_id"]}, {"$set": sets})
        await audit.log(user, "m365.options", "user", user["_id"], after=sets)
    if sets.get("calendar_sync") is True:
        await calendar_sync.sync_user(user["_id"])
    elif sets.get("calendar_sync") is False:
        await calendar_sync.remove_all(user["_id"])
    return links.public(await links.for_user(user["_id"]))


@router.post("/calendar/sync")
async def sync_now(user: dict = Depends(current_user)):
    """"Sync now" under Account > Settings."""
    from fastapi import HTTPException
    r = await calendar_sync.sync_user(user["_id"])
    if r.get("skipped"):
        raise HTTPException(409, "Turn on Outlook calendar sync first")
    return r


@router.get("/mock/calendar")
async def mock_calendar(user: dict = Depends(current_user)):
    """Mock mode only: the events JB Elite One put in this person's pretend Outlook calendar (demos and tests)."""
    from fastapi import HTTPException
    if m365.mode() != "mock":
        raise HTTPException(404, "Not found")
    link = await links.for_user(user["_id"])
    rows = [r async for r in db.mock_calendar.find({"upn": (link or {}).get("upn")}).sort("start.dateTime", 1)] if link else []
    return {"items": [{"id": r["_id"], "subject": r["subject"], "start": r["start"]["dateTime"], "end": r["end"]["dateTime"],
                       "location": r["location"]["displayName"]} for r in rows]}


@router.delete("/link")
async def unlink(user: dict = Depends(current_user)):
    await calendar_sync.remove_all(user["_id"])
    removed = await links.unlink(user["_id"])
    if removed:
        await audit.log(user, "auth.microsoft_unlinked", "user", user["_id"])
    return links.public(None)
