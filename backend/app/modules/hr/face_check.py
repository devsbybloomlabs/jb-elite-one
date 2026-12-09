"""P18C: does a clock-in photo look like the person? After a clock-in with a photo, the AI layer compares it with the
person's profile photo (a vision call, task `clockin_face_check`). A clear match is just recorded. An unsure or
mismatched result goes to the AI review queue (always a person, never auto-approved) for HR, with both photos side by
side. It never blocks or undoes the clock-in; HR's decision only marks the row.

Privacy: the two photos go only to the configured AI provider, nothing else is sent about the person, and the clock-in
privacy notice says the photo may be checked. Rule `clockin_face_check` is PLACEHOLDER until JB Elite approves it."""

import asyncio
import base64
import logging

from app.ai import gateway, llm
from app.core import files
from app.core.db import db
from app.core.ids import now
from app.core.notifications import notify
from app.rules import get, seed, validator

log = logging.getLogger("hr.face_check")

DEFAULT_RULE = {"enabled": True, "roles": ["sales_rep", "sales_manager", "service_engineer", "service_manager"],
                "match_threshold": 0.8, "unsure_threshold": 0.5, "timeout_seconds": 20}
IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp"}  # a vision model cannot read SVG or HEIC here

SCHEMA = {"type": "object", "properties": {
    "result": {"type": "string", "enum": ["match", "unsure", "mismatch"]},
    "confidence": {"type": "number"}, "note": {"type": "string"}},
    "required": ["result", "confidence"], "additionalProperties": False}
SYSTEM = ("You compare two photos for a workplace attendance check. Image 1 is the person's saved profile photo; image 2 "
          "was taken when they clocked in. Say whether both show the same person: match, unsure (cannot tell, for "
          "example poor light or a face turned away) or mismatch. Give a confidence from 0 to 1 and one short neutral "
          "sentence. Never describe a person's appearance beyond this comparison.")


@validator("clockin_face_check")
def _validate(value):
    if not isinstance(value, dict):
        raise ValueError("clockin_face_check must be an object")
    if not isinstance(value.get("enabled", True), bool):
        raise ValueError("enabled must be true or false")
    if not all(isinstance(r, str) for r in value.get("roles", [])):
        raise ValueError("roles is a list of role ids")
    for k in ("match_threshold", "unsure_threshold"):
        v = value.get(k, DEFAULT_RULE[k])
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 <= v <= 1:
            raise ValueError(f"{k} is a number from 0 to 1")


async def seed_rules(db_):
    await seed(db_, "clockin_face_check", DEFAULT_RULE, category="hr", label="Clock-in selfie check",
               description="Compare each clock-in photo with the person's profile photo for the chosen roles. Doubtful "
                           "or mismatched photos go to HR in the AI review queue; the clock-in is never blocked (P18C).",
               placeholder=True)


async def rule() -> dict:
    return {**DEFAULT_RULE, **(await get("clockin_face_check", {}) or {})}


def _profile_image(user: dict) -> dict | None:
    head, _, data = (user.get("photo") or "").partition(",")
    if not head.startswith("data:image/") or not data:
        return None
    media = head[5:].split(";")[0]
    if media not in IMAGE_TYPES:
        return None
    try:
        return {"media_type": media, "data": base64.b64decode(data)}
    except Exception:
        return None


def _verdict(data: dict | None, cfg: dict) -> tuple[str, float | None, str]:
    """Normalise the model's answer; a score below the thresholds can only lower the verdict, never raise it."""
    if not data:
        return "unchecked", None, "The AI could not check this photo."
    res, conf = data.get("result"), data.get("confidence")
    conf = float(conf) if isinstance(conf, (int, float)) and not isinstance(conf, bool) else None
    if res not in ("match", "unsure", "mismatch"):
        return "unchecked", conf, "The AI gave no usable answer."
    if res == "match" and (conf is None or conf < cfg["match_threshold"]):
        res = "unsure"
    elif res == "unsure" and conf is not None and conf < cfg["unsure_threshold"] / 2:
        res = "mismatch"
    return res, conf, str(data.get("note") or "")[:200]


async def check(att: dict, emp: dict, user: dict, photo: dict, data: bytes, filename: str | None) -> dict | None:
    """Run the check for one clock-in and store `face_check` on the attendance row. Never raises."""
    try:
        cfg = await rule()
        if not cfg["enabled"] or not (set(user.get("role_ids") or []) & set(cfg["roles"])):
            return None
        profile = _profile_image(user)
        if not profile or photo.get("content_type") not in IMAGE_TYPES:
            fc = {"status": "no_reference", "at": now()}
            await db.attendance.update_one({"_id": att["_id"]}, {"$set": {"face_check": fc}})
            return fc
        prompt = f"Compare the saved profile photo (image 1) with the clock-in photo (image 2). Clock-in file: {filename or 'photo'}."
        raw = await asyncio.wait_for(
            llm.structured("clockin_face_check", SYSTEM, prompt, SCHEMA, fast=True, company_id=att.get("company_id"),
                           ref=att["_id"], images=[profile, {"media_type": photo["content_type"], "data": data}]),
            timeout=cfg["timeout_seconds"])
        res, conf, note = _verdict(raw, cfg)
        fc = {"status": res, "confidence": conf, "note": note, "at": now()}
        if res in ("unsure", "mismatch"):
            who = emp.get("name") or user.get("name")
            when = att.get("time_in")
            out = await gateway.decide(
                "clockin_face_check", confidence=conf, proposed={"result": res, "note": note},
                context={"attendance_id": att["_id"], "employee_id": emp["_id"], "user_id": user["_id"], "result": res,
                         "date": att.get("date"), "time": when.isoformat() if hasattr(when, "isoformat") else None},
                summary=f"{who}'s clock-in photo {'does not match' if res == 'mismatch' else 'could not be matched to'} their profile photo",
                company_id=att.get("company_id"), require_review="A person checks every doubtful clock-in photo",
                route_to_role="hr_officer")
            fc["review_id"] = out.get("review_id")
        await db.attendance.update_one({"_id": att["_id"]}, {"$set": {"face_check": fc}})
        return fc
    except Exception as e:  # the clock-in is already saved; a failed check just leaves it unchecked
        log.warning("clock-in face check failed: %s", e)
        return None


@gateway.on_resolved("clockin_face_check")
async def _resolved(review: dict, approved: bool, final, user: dict):
    """HR approves (accept the photo) or rejects (flag for HR and tell them)."""
    ctx = review.get("context") or {}
    status = "accepted" if approved else "flagged"
    await db.attendance.update_one({"_id": ctx.get("attendance_id")}, {"$set": {
        "face_check.status": status, "face_check.decided_by": user["_id"], "face_check.decided_at": now()}})
    if not approved:
        emp = await db.employees.find_one({"_id": ctx.get("employee_id")}, {"name": 1}) or {}
        await notify(title="Clock-in photo flagged", body=f"{emp.get('name') or 'An employee'}'s clock-in photo on {ctx.get('date')} was "
                     "flagged as not matching their profile photo.", tier="standard", roles=["hr_officer"],
                     link="/hr/attendance", entity="attendance", entity_id=ctx.get("attendance_id"))
