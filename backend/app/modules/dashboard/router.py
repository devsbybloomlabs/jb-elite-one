from fastapi import APIRouter, HTTPException

from app.core.db import db

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
async def dashboard():
    doc = await db.dashboard.find_one({"_id": "ceo-dashboard"}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Dashboard data not seeded")
    return doc
