"""SharePoint / OneDrive document storage (P26D). The file backend of app/core/files.py (FILES_BACKEND=sharepoint) and the
"Save to SharePoint" action both use this. Mock keeps bytes in `mock_sharepoint`; Graph uses the drive API
(/drives/{drive-id}/root:/{path}:/content, an upload session above 4 MB) with Files.ReadWrite.All or, better,
Sites.Selected plus a grant on the one site. UNPROVEN until it runs on a tenant.
Config: SHAREPOINT_SITE_ID (used to find the drive when SHAREPOINT_DRIVE_ID is empty), SHAREPOINT_DRIVE_ID,
SHAREPOINT_FOLDER (root folder, default "JB Elite One")."""

import re
from urllib.parse import quote

import httpx

from app.core.db import db
from app.core.ids import new_id, now
from app.core.settings_store import get_setting
from app.integrations import m365

SMALL = 4 * 1024 * 1024


def folder() -> str:
    return (get_setting("SHAREPOINT_FOLDER", "") or "JB Elite One").strip("/ ")


def safe(part: str) -> str:
    """One path segment SharePoint accepts."""
    return re.sub(r'[\\/:*?"<>|#%~&{}]+', "_", (part or "file")).strip(" .")[:120] or "file"


class MockSharePoint:
    name = "mock"

    async def put(self, path: str, data: bytes, content_type: str) -> dict:
        iid = new_id("spi")
        await db.mock_sharepoint.insert_one({"_id": iid, "path": path, "data": data, "content_type": content_type,
                                             "size": len(data), "at": now()})
        return {"item_id": iid, "drive_id": "mock-drive", "web_url": f"https://mock.sharepoint.local/{quote(path)}"}

    async def get(self, item_id: str, drive_id: str | None = None) -> bytes:
        row = await db.mock_sharepoint.find_one({"_id": item_id})
        if not row:
            raise FileNotFoundError(item_id)
        return bytes(row["data"])

    async def ping(self) -> str:
        return "mock SharePoint ready (files kept in the app database)"


class GraphSharePoint:
    name = "graph"

    async def _drive(self) -> str:
        from app.integrations.m365.graph import _call
        d = get_setting("SHAREPOINT_DRIVE_ID")
        if d:
            return d
        site = get_setting("SHAREPOINT_SITE_ID")
        if not site:
            raise RuntimeError("SHAREPOINT_SITE_ID or SHAREPOINT_DRIVE_ID is not set")
        return (await _call("GET", f"/sites/{site}/drive"))["id"]

    async def put(self, path: str, data: bytes, content_type: str) -> dict:
        from app.integrations.m365.graph import GRAPH, _access_token, _call
        drive = await self._drive()
        enc = quote(path)
        token = await _access_token()
        async with httpx.AsyncClient(timeout=120) as c:
            if len(data) <= SMALL:
                r = await c.put(f"{GRAPH}/drives/{drive}/root:/{enc}:/content", content=data,
                                headers={"Authorization": f"Bearer {token}", "Content-Type": content_type})
                if r.status_code >= 400:
                    raise RuntimeError(f"SharePoint upload failed ({r.status_code})")
                item = r.json()
            else:
                s = await _call("POST", f"/drives/{drive}/root:/{enc}:/createUploadSession",
                                json={"item": {"@microsoft.graph.conflictBehavior": "rename"}})
                item, step = {}, 320 * 1024 * 10
                for i in range(0, len(data), step):
                    chunk = data[i:i + step]
                    r = await c.put(s["uploadUrl"], content=chunk, headers={
                        "Content-Range": f"bytes {i}-{i + len(chunk) - 1}/{len(data)}"})
                    if r.status_code >= 400:
                        raise RuntimeError(f"SharePoint upload failed ({r.status_code})")
                    item = r.json() or item
        return {"item_id": item["id"], "drive_id": drive, "web_url": item.get("webUrl")}

    async def get(self, item_id: str, drive_id: str | None = None) -> bytes:
        from app.integrations.m365.graph import GRAPH, _access_token
        drive = drive_id or await self._drive()
        async with httpx.AsyncClient(timeout=120, follow_redirects=True) as c:
            r = await c.get(f"{GRAPH}/drives/{drive}/items/{item_id}/content",
                            headers={"Authorization": f"Bearer {await _access_token()}"})
        if r.status_code >= 400:
            raise FileNotFoundError(f"SharePoint read failed ({r.status_code})")
        return r.content

    async def ping(self) -> str:
        from app.integrations.m365.graph import _call
        d = await self._drive()
        info = await _call("GET", f"/drives/{d}")
        return f"drive \"{info.get('name')}\" reachable"


def sharepoint():
    return GraphSharePoint() if m365.mode() == "graph" else MockSharePoint()
