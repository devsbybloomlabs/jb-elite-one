"""Machine AI (MAI-01..06, INT-08). Mounted under /api/service by service/router.py.

- MAI-01 / INT-08: machine data files uploaded from a USB stick or pushed by the equipment interface, read by the
  parser for the machine's model (`app/integrations/machines`); the file goes to GridFS, rows to `machine_logs`.
- MAI-02: PPJ (parts per jam) trend, jam rate, top alarms and recurring failures (repeating alarm codes and repeat
  tickets on the serial).
- MAI-03 / MAI-06: diagnosis from a facts block (`llm.structured("machine_diagnosis")` + `gateway.decide`): likely
  root causes with evidence, signs of deterioration, remote fix steps and whether a site visit is really needed.
- MAI-04: wear part lifecycle per machine: rule life (`part_lifecycle`), blended with observed replacement intervals
  once the machine has 3 or more replacements of the part.
- MAI-05: spare parts, PM, corrective actions, service contract and upgrade recommendations.

`machine_health` keeps one row per analysed machine (risk, reasons, latest metrics) for the fleet list and the
CEO view seam `fleet_risk(scope)`."""

import math
import re
import statistics
from collections import Counter
from datetime import date, datetime, timedelta
from types import SimpleNamespace

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from pymongo import UpdateOne

from app.ai import gateway, llm, safety
from app.core import audit, files
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.integrations import machines as parsers
from app.modules.common import actor
from app.modules.intel.rules import DEFAULT_MACHINE_THRESHOLDS, DEFAULT_PART_LIFECYCLE
from app.modules.service import common
from app.rules import get

router = APIRouter()
RISK_ORDER = {"high": 0, "medium": 1, "low": 2, "unknown": 3}
CSV_TYPES = {"text/csv", "text/plain", "application/vnd.ms-excel", "application/csv", "application/octet-stream"}
MAX_FILE = 10 * 1024 * 1024
SOURCES = ("usb", "interface")
REPEAT_TICKET_DAYS = 90

register(Dataset("machine_health", "Machine health", "machine_health", "service",
                 [("serial_no", "Serial"), ("model", "Model"), ("customer_name", "Customer"), ("risk", "Risk"),
                  ("score", "Score"), ("reason", "Main reason"), ("latest.ppj", "Latest PPJ"),
                  ("last_upload_at", "Last upload", "date")],
                 scoped=True, sort=[("score", -1)]))

_indexed = False


async def ensure_indexes():
    """Call from service/router.ensure_indexes (lead); also run once lazily on first use."""
    global _indexed
    await db.machine_logs.create_index([("serial_no", 1), ("at", 1)], unique=True)
    await db.machine_logs.create_index("upload_id")
    await db.machine_uploads.create_index([("serial_no", 1), ("at", -1)])
    await db.machine_health.create_index([("company_id", 1), ("score", -1)])
    await db.machine_health.create_index("risk")
    _indexed = True


async def _lazy_indexes():
    if not _indexed:
        await ensure_indexes()


# ---------- lookups ----------

async def machine(serial: str, user: dict | None) -> dict:
    q = {"serial_no": serial, **(scope_filter(user) if user else {})}
    eq = await db.installed_equipment.find_one(q)
    if not eq:
        raise HTTPException(404, "Machine not found")
    return eq


async def customer_name(code: str | None) -> str | None:
    if not code:
        return None
    c = await db.customers.find_one({"code": code}, {"name": 1})
    return (c or {}).get("name")


def _today() -> date:
    return local_today()


def _d(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def finite(v):
    """Non-finite floats (NaN, Infinity) become None, recursively, so an old bad row never breaks JSON output."""
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, dict):
        return {k: finite(x) for k, x in v.items()}
    if isinstance(v, list):
        return [finite(x) for x in v]
    return v


def _log(r: dict) -> dict:
    r = finite(r)
    for k in ("units", "jams"):
        if not isinstance(r.get(k), (int, float)) or r[k] < 0:
            r[k] = 0
    return r


# ---------- MAI-02 analysis ----------

async def analyze(eq: dict, days: int = 30) -> dict:
    th = {**DEFAULT_MACHINE_THRESHOLDS, **(await get("machine_thresholds", DEFAULT_MACHINE_THRESHOLDS) or {})}
    serial = eq["serial_no"]
    last = await db.machine_logs.find_one({"serial_no": serial}, sort=[("at", -1)])
    out = {"serial_no": serial, "days": days, "has_data": bool(last), "thresholds": th, "daily": [], "top_alarms": [],
           "recurring": [], "repeat_tickets": [], "ppj": None, "ppj_first": None, "ppj_second": None,
           "ppj_drop_pct": None, "deteriorating": False, "jam_rate_per_10k": None, "units": 0, "jams": 0,
           "latest": None, "temp_max": None, "window": None}
    since_t = now() - timedelta(days=REPEAT_TICKET_DAYS)
    tickets = [t async for t in db.tickets.find({"serial_no": serial, "created_at": {"$gte": since_t}},
                                                 {"number": 1, "subject": 1, "status": 1, "created_at": 1})
               .sort("created_at", -1).limit(20)]
    if len(tickets) >= 2:
        out["repeat_tickets"] = [{"id": t["_id"], "number": t.get("number"), "subject": t.get("subject"),
                                  "status": t.get("status"), "created_at": t.get("created_at")} for t in tickets]
    if not last:
        return out
    # the window ends at the latest reading so an old upload still analyses, but never after now: a stray
    # future-dated row (stored before uploads were checked) must not drag the window away from the real data
    last = _log(last)
    end = min(last["at"], now())
    start = end - timedelta(days=days)
    rows = [_log(r) async for r in db.machine_logs.find({"serial_no": serial, "at": {"$gt": start, "$lte": end}},
                                                        {"_id": 0, "at": 1, "units": 1, "jams": 1, "alarms": 1,
                                                         "ppj": 1, "temp_c": 1, "uph": 1}).sort("at", 1)]
    out["window"] = {"from": rows[0]["at"] if rows else None, "to": end}
    by_day: dict[str, dict] = {}
    alarms: Counter = Counter()
    alarm_last: dict[str, datetime] = {}
    for r in rows:
        k = r["at"].date().isoformat()
        d = by_day.setdefault(k, {"date": k, "units": 0, "jams": 0, "alarms": 0})
        d["units"] += r.get("units") or 0
        d["jams"] += r.get("jams") or 0
        d["alarms"] += len(r.get("alarms") or [])
        for a in r.get("alarms") or []:
            alarms[a] += 1
            alarm_last[a] = r["at"]
    for d in by_day.values():
        d["ppj"] = round(d["units"] / d["jams"]) if d["jams"] else None
        d["jam_rate_per_10k"] = round(d["jams"] / d["units"] * 10000, 2) if d["units"] else None
    out["daily"] = sorted(by_day.values(), key=lambda d: d["date"])
    units, jams = sum(r.get("units") or 0 for r in rows), sum(r.get("jams") or 0 for r in rows)
    out["units"], out["jams"] = units, jams
    out["ppj"] = round(units / jams) if jams else None
    out["jam_rate_per_10k"] = round(jams / units * 10000, 2) if units else None
    half = len(rows) // 2
    if half:
        def ppj(rs):
            u, j = sum(r.get("units") or 0 for r in rs), sum(r.get("jams") or 0 for r in rs)
            return round(u / j) if j else None
        first, second = ppj(rows[:half]), ppj(rows[half:])
        out["ppj_first"], out["ppj_second"] = first, second
        if first and second:
            out["ppj_drop_pct"] = round((first - second) / first * 100, 1)
            out["deteriorating"] = out["ppj_drop_pct"] >= th["ppj_drop_pct"]
    temps = [r["temp_c"] for r in rows if r.get("temp_c") is not None]
    out["temp_max"] = max(temps) if temps else None
    lr = rows[-1] if rows else last
    tail = rows[-6:] or [last]
    tu, tj = sum(r.get("units") or 0 for r in tail), sum(r.get("jams") or 0 for r in tail)
    out["latest"] = {"at": lr["at"], "uph": lr.get("uph"), "ppj": round(tu / tj) if tj else None,
                     "temp_c": lr.get("temp_c"), "alarms": lr.get("alarms") or []}
    out["top_alarms"] = [{"code": c, "count": n, "meaning": parsers.ALARMS.get(c, {}).get("meaning", "Unknown alarm"),
                          "last_at": alarm_last[c]} for c, n in alarms.most_common(8)]
    out["recurring"] = [{**a, **{k: parsers.ALARMS.get(a["code"], {}).get(k) for k in
                                 ("cause", "remote_fix", "corrective", "onsite", "part")}}
                        for a in out["top_alarms"] if a["count"] >= th["recurring_alarm_count"]]
    return out


# ---------- MAI-04 parts lifecycle ----------

async def prediction(eq: dict, analysis: dict | None = None) -> dict:
    life = await get("part_lifecycle", DEFAULT_PART_LIFECYCLE) or DEFAULT_PART_LIFECYCLE
    serial = eq["serial_no"]
    replaced: dict[str, list[date]] = {}
    async for r in db.service_reports.find({"serial_no": serial, "parts_used.0": {"$exists": True}},
                                           {"parts_used": 1, "repair_end": 1, "created_at": 1}):
        day = _d(r.get("repair_end") or r.get("created_at"))
        for p in r.get("parts_used") or []:
            if day and p.get("sku"):
                replaced.setdefault(p["sku"], []).append(day)
    skus = sorted({k for k in life if k != "*"} | set(replaced))
    descs = {i["sku"]: i.get("description") async for i in
             db.inventory_items.find({"sku": {"$in": skus}}, {"sku": 1, "description": 1, "category": 1})}
    signals = {a.get("part"): a for a in (analysis or {}).get("recurring") or [] if a.get("part")}
    install = _d(eq.get("install_date")) or _today()
    today = _today()
    parts = []
    for sku in skus:
        days = sorted(set(replaced.get(sku, [])))
        rule = int(life.get(sku) or life.get("*") or 270)
        intervals = [(b - a).days for a, b in zip(days, days[1:]) if (b - a).days > 0]
        observed = round(statistics.median(intervals)) if intervals else None
        if len(days) >= 3 and observed:
            w = len(intervals) / (len(intervals) + 2)
            expected, method = round(rule * (1 - w) + observed * w), "blended"
        else:
            expected, method = rule, "rule"
        last = days[-1] if days else install
        due = last + timedelta(days=expected)
        left = (due - today).days
        sig = signals.get(sku)
        risk = "high" if left < 0 or sig else "medium" if left <= 30 else "low"
        parts.append({"sku": sku, "description": descs.get(sku) or sku, "last_replaced": last.isoformat(),
                      "basis": "replacement" if days else "install", "replacements": len(days),
                      "rule_life_days": rule, "observed_life_days": observed, "expected_life_days": expected,
                      "method": method, "predicted_due": due.isoformat(), "days_left": left, "risk": risk,
                      "signal": f"Alarm {sig['code']} ({sig['meaning']}) x{sig['count']} points at this part"
                                if sig else None})
    parts.sort(key=lambda p: (RISK_ORDER[p["risk"]], p["days_left"]))
    return {"serial_no": serial, "as_of": today.isoformat(), "parts": parts}


# ---------- health / risk ----------

def score(analysis: dict, pred: dict) -> dict:
    th = analysis["thresholds"]
    reasons: list[tuple[int, str]] = []
    if analysis.get("deteriorating"):
        reasons.append((3, f"PPJ down {analysis['ppj_drop_pct']:g}% ({analysis['ppj_first']} to "
                           f"{analysis['ppj_second']}) over {analysis['days']} days"))
    lp = (analysis.get("latest") or {}).get("ppj")
    if lp is not None and lp < th["ppj_min"]:
        reasons.append((2, f"Latest PPJ {lp} is below {th['ppj_min']}"))
    for a in analysis.get("recurring")[:2]:
        reasons.append((2, f"Alarm {a['code']} ({a['meaning']}) {a['count']} times"))
    over = [p for p in pred["parts"] if p["days_left"] < 0]
    soon = [p for p in pred["parts"] if 0 <= p["days_left"] <= 30 and p["basis"] == "replacement"]
    if over and analysis.get("has_data"):  # known replacement history weighs more than an install-date estimate
        known = [p for p in over if p["basis"] == "replacement"]
        p = (known or over)[0]
        reasons.append((2 if known else 1, f"{p['sku']} past its expected life since {p['predicted_due']}"))
    elif soon and analysis.get("has_data"):
        reasons.append((1, f"{soon[0]['sku']} due {soon[0]['predicted_due']}"))
    if analysis.get("repeat_tickets"):
        reasons.append((1, f"{len(analysis['repeat_tickets'])} tickets in {REPEAT_TICKET_DAYS} days"))
    total = sum(s for s, _ in reasons)
    risk = "unknown" if not analysis.get("has_data") else "high" if total >= 4 else "medium" if total >= 2 else "low"
    reasons.sort(key=lambda x: -x[0])
    return {"risk": risk, "score": total, "reasons": [r for _, r in reasons],
            "reason": reasons[0][1] if reasons else ("No fault signals" if analysis.get("has_data") else "No data yet")}


async def refresh_health(eq: dict, days: int = 30) -> dict:
    analysis = await analyze(eq, days)
    pred = await prediction(eq, analysis)
    s = score(analysis, pred)
    last_up = await db.machine_uploads.find_one({"serial_no": eq["serial_no"]}, {"at": 1}, sort=[("at", -1)])
    row = finite({"serial_no": eq["serial_no"], "company_id": eq.get("company_id"),
                  "customer_code": eq.get("customer_code"),
                  "customer_name": await customer_name(eq.get("customer_code")), "model": eq.get("model"),
                  **s, "latest": analysis.get("latest"), "ppj": analysis.get("ppj"),
                  "ppj_drop_pct": analysis.get("ppj_drop_pct"), "jam_rate_per_10k": analysis.get("jam_rate_per_10k"),
                  "has_data": analysis["has_data"], "last_upload_at": (last_up or {}).get("at"), "updated_at": now()})
    if eq.get("seed") == "p7" or eq.get("test"):
        row["test"] = bool(eq.get("test"))
    if analysis["has_data"]:
        await db.machine_health.update_one({"_id": eq["serial_no"]}, {"$set": row}, upsert=True)
    return {**row, "analysis": analysis, "prediction": pred}


async def fleet_risk(scope: dict | None = None) -> list[dict]:
    """CEO-04 seam: machines at medium or high risk, worst first, `[{serial_no, customer_name, model, risk, reason}]`.
    scope (all optional): company_id (str or list), company_ids (list, "*" = all), country, customer_code, limit."""
    scope = scope or {}
    q: dict = {"risk": {"$in": ["high", "medium"]}, "test": {"$ne": True}}
    comp = scope.get("company_id") or scope.get("company_ids")
    if isinstance(comp, str):
        q["company_id"] = comp
    elif isinstance(comp, (list, tuple)) and comp and "*" not in comp:
        q["company_id"] = {"$in": list(comp)}
    if scope.get("customer_code"):
        q["customer_code"] = scope["customer_code"]
    if scope.get("country"):
        codes = await db.customers.distinct("code", {"country": scope["country"]})
        q["customer_code"] = {"$in": codes}
    rows = [r async for r in db.machine_health.find(q, {"serial_no": 1, "customer_name": 1, "model": 1, "risk": 1,
                                                        "reason": 1, "score": 1, "company_id": 1})
            .sort("score", -1).limit(int(scope.get("limit") or 50))]
    rows.sort(key=lambda r: (RISK_ORDER.get(r["risk"], 9), -(r.get("score") or 0)))
    return [{"serial_no": r["serial_no"], "customer_name": r.get("customer_name"), "model": r.get("model"),
             "risk": r["risk"], "reason": r.get("reason"), "company_id": r.get("company_id"),
             "link": f"/service/machines/{r['serial_no']}"} for r in rows]


# ---------- MAI-05 recommendations ----------

async def recommendations(eq: dict, analysis: dict, pred: dict) -> dict:
    serial = eq["serial_no"]
    today = _today()
    rec = {"spares": [], "pm": [], "corrective": [], "contract": [], "upgrade": []}
    for p in pred["parts"]:
        if p["risk"] in ("high", "medium"):
            why = p["signal"] or (f"Past its expected life since {p['predicted_due']}" if p["days_left"] < 0
                                  else f"Due {p['predicted_due']} ({p['days_left']} days)")
            rec["spares"].append({"title": f"Stock and quote {p['sku']} ({p['description']})", "sku": p["sku"],
                                  "qty": 1, "reason": why, "risk": p["risk"], "link": f"/inventory?q={p['sku']}"})
    pm = await db.pm_schedules.find_one({"serial_no": serial})
    if not pm:
        rec["pm"].append({"title": "Set up a preventive maintenance schedule", "reason": "No PM schedule on record",
                          "link": "/service/pm"})
    elif pm.get("next_due"):
        due = _d(pm["next_due"])
        if due and (due - today).days <= 30:
            rec["pm"].append({"title": f"PM due {pm['next_due']}", "reason": "Combine the visit with the parts above"
                              if rec["spares"] else "Scheduled preventive maintenance", "link": "/service/pm"})
        if analysis.get("deteriorating") and due and (due - today).days > 30:
            rec["pm"].append({"title": "Bring the next PM forward", "reason": f"PPJ down {analysis['ppj_drop_pct']:g}%"
                              f", next PM not until {pm['next_due']}", "link": "/service/pm"})
    for a in analysis.get("recurring") or []:
        if a.get("corrective"):
            rec["corrective"].append({"title": a["corrective"], "reason": f"Alarm {a['code']} ({a['meaning']}) "
                                      f"{a['count']} times in {analysis['days']} days", "onsite": bool(a.get("onsite")),
                                      "link": f"/service/machines/{serial}"})
    if analysis.get("deteriorating") and not rec["corrective"]:
        rec["corrective"].append({"title": "Inspect the pick head, belts and contactor for wear",
                                  "reason": f"PPJ down {analysis['ppj_drop_pct']:g}% with no single alarm behind it",
                                  "onsite": True, "link": f"/service/machines/{serial}"})
    if analysis.get("repeat_tickets"):
        rec["corrective"].append({"title": "Root cause review of repeat tickets",
                                  "reason": f"{len(analysis['repeat_tickets'])} tickets on this machine in "
                                            f"{REPEAT_TICKET_DAYS} days", "onsite": False,
                                  "link": f"/service/tickets?serial={serial}"})
    contract = await common.active_contract(eq.get("customer_code"), serial)
    if not contract:
        rec["contract"].append({"title": "Offer a service contract", "reason": "No active contract covers this machine",
                                "link": "/service/pm"})
    elif _d(contract.get("end")) and (_d(contract["end"]) - today).days <= 60:
        rec["contract"].append({"title": f"Renew contract {contract.get('number') or ''}".strip(),
                                "reason": f"Ends {contract['end']}", "link": "/service/pm"})
    repl = _d(eq.get("replacement_date"))
    if repl and (repl - today).days <= 365:
        rec["upgrade"].append({"title": "Propose a replacement handler",
                               "reason": f"Replacement date {repl.isoformat()}" + (" (passed)" if repl < today else ""),
                               "link": f"/service/machines/{serial}"})
    if eq.get("upgrade_note"):
        rec["upgrade"].append({"title": eq["upgrade_note"], "reason": "Noted on the installed base record",
                               "link": f"/service/machines/{serial}"})
    return {"serial_no": serial, **rec, "count": sum(len(v) for v in rec.values())}


# ---------- MAI-03 / MAI-06 diagnosis ----------

CAUSE = {"type": "object", "additionalProperties": False, "required": ["cause", "evidence", "confidence"],
         "properties": {"cause": {"type": "string"}, "evidence": {"type": "string"}, "confidence": {"type": "number"}}}
DIAG_SCHEMA = {"type": "object", "additionalProperties": False,
               "required": ["root_causes", "deterioration", "remote_fix_steps", "onsite_needed", "confidence"],
               "properties": {"root_causes": {"type": "array", "items": CAUSE},
                              "deterioration": {"type": "array", "items": {"type": "string"}},
                              "remote_fix_steps": {"type": "array", "items": {"type": "string"}},
                              "onsite_needed": {"type": "boolean"}, "confidence": {"type": "number"}}}
DIAG_SYSTEM = (
    "You are JB Elite's remote diagnosis assistant for semiconductor test handlers. From the facts block only "
    "(machine log figures, alarm catalogue entries, wear part predictions and past tickets), list the likely root "
    "causes (most likely first) each with the evidence figures copied from the facts and a confidence, the signs of "
    "deterioration, the remote fix steps an engineer can talk the customer through, and whether a site visit is "
    "needed. Prefer a remote fix when the alarm catalogue says one exists, to avoid unnecessary site visits. Never "
    "invent figures. Give an overall confidence between 0 and 1. " + safety.UNTRUSTED_RULE)


def facts(eq: dict, analysis: dict, pred: dict, ticket: dict | None) -> str:
    th = analysis["thresholds"]
    lines = [f"Machine: {eq['serial_no']} ({eq.get('model')})", f"Window days: {analysis['days']}",
             f"Has data: {'yes' if analysis['has_data'] else 'no'}",
             f"PPJ overall: {analysis['ppj']}", f"PPJ first half: {analysis['ppj_first']}",
             f"PPJ second half: {analysis['ppj_second']}", f"PPJ drop pct: {analysis['ppj_drop_pct']}",
             f"Drop threshold pct: {th['ppj_drop_pct']}", f"PPJ min: {th['ppj_min']}",
             f"Latest PPJ: {(analysis.get('latest') or {}).get('ppj')}",
             f"Jam rate per 10k: {analysis['jam_rate_per_10k']}", f"Max temp C: {analysis['temp_max']}"]
    rec = {a["code"] for a in analysis["recurring"]}
    for a in analysis["top_alarms"]:
        info = parsers.ALARMS.get(a["code"], {})
        lines.append(f"Alarm: {a['code']} | count={a['count']} | recurring={'yes' if a['code'] in rec else 'no'} | "
                     f"meaning={a['meaning']} | cause={info.get('cause', 'unknown')} | "
                     f"remote_fix={info.get('remote_fix', 'none')} | onsite={'yes' if info.get('onsite') else 'no'}")
    for p in pred["parts"][:6]:
        lines.append(f"Part: {p['sku']} | {p['description']} | due={p['predicted_due']} | days_left={p['days_left']} "
                     f"| risk={p['risk']} | alarm_signal={'yes' if p['signal'] else 'no'}")
    for t in analysis["repeat_tickets"][:5]:
        lines.append(f"Past ticket: {t['id']} | {t['number']} | {t['subject']}")
    if ticket:
        lines.append("Current ticket:")
        lines.append(safety.untrusted(f"{ticket.get('subject', '')}\n{ticket.get('description', '')}", "ticket"))
    return "\n".join(lines)


def sources(eq: dict, analysis: dict, ticket: dict | None, uploads: list[dict]) -> list[dict]:
    s = [{"type": "machine", "id": eq["serial_no"], "label": f"{eq['serial_no']} ({eq.get('model')})",
          "link": f"/service/machines/{eq['serial_no']}"}]
    s += [{"type": "machine_upload", "id": u["_id"], "label": f"Data upload {u['file']['name']} ({u['rows']} rows)",
           "link": f"/service/machines/{eq['serial_no']}"} for u in uploads[:3]]
    s += [{"type": "ticket", "id": t["id"], "label": f"{t['number']}: {t['subject']}",
           "link": f"/service/tickets/{t['id']}"} for t in analysis["repeat_tickets"][:5]]
    if ticket and ticket["_id"] not in {x["id"] for x in s}:
        s.append({"type": "ticket", "id": ticket["_id"], "label": f"{ticket.get('number')}: {ticket.get('subject')}",
                  "link": f"/service/tickets/{ticket['_id']}"})
    return s


async def diagnose(eq: dict, user: dict, *, ticket: dict | None = None, days: int = 30) -> dict:
    analysis = await analyze(eq, days)
    pred = await prediction(eq, analysis)
    uploads = [u async for u in db.machine_uploads.find({"serial_no": eq["serial_no"]}).sort("at", -1).limit(3)]
    data = await llm.structured("machine_diagnosis", DIAG_SYSTEM, facts(eq, analysis, pred, ticket), DIAG_SCHEMA,
                                company_id=eq.get("company_id"), ref=eq["serial_no"])
    if data is None:
        data = {"root_causes": [{"cause": a["cause"], "evidence": f"{a['code']} x{a['count']}", "confidence": 0.5}
                                for a in analysis["recurring"] if a.get("cause")],
                "deterioration": [], "remote_fix_steps": [a["remote_fix"] for a in analysis["recurring"]
                                                          if a.get("remote_fix")],
                "onsite_needed": True, "confidence": None}
        outcome = {"outcome": "review", "reason": "The AI could not process this machine"}
    else:
        outcome = await gateway.decide(
            "machine_diagnosis", confidence=data.get("confidence"),
            proposed={"serial_no": eq["serial_no"], "onsite_needed": data["onsite_needed"],
                      "root_causes": [c["cause"] for c in data["root_causes"][:5]]},
            context={"serial_no": eq["serial_no"], "ticket_id": (ticket or {}).get("_id")},
            company_id=eq.get("company_id"), summary=f"Diagnosis {eq['serial_no']} ({eq.get('model')})")
    result = {"id": new_id("mdx"), "serial_no": eq["serial_no"], "at": now(), "by": actor(user),
              "root_causes": data.get("root_causes", [])[:6], "deterioration": data.get("deterioration", [])[:6],
              "remote_fix_steps": data.get("remote_fix_steps", [])[:8], "onsite_needed": bool(data.get("onsite_needed")),
              "visit_avoidable": not data.get("onsite_needed"), "confidence": data.get("confidence"),
              "outcome": outcome.get("outcome"), "review_id": outcome.get("review_id"),
              "sources": sources(eq, analysis, ticket, uploads), "ticket_id": (ticket or {}).get("_id"),
              "days": days}
    await db.machine_health.update_one({"_id": eq["serial_no"]}, {"$set": {"last_diagnosis": result}})
    if ticket:
        await db.tickets.update_one({"_id": ticket["_id"]}, {
            "$set": {"ai.machine_diagnosis": result, "updated_at": now()},
            "$push": {"events": {"at": now(), "by": actor(user), "type": "machine_diagnosis",
                                 "onsite_needed": result["onsite_needed"], "outcome": result["outcome"]}}})
    return result


async def ingest(eq: dict, name: str, ctype: str, data: bytes, source: str, user: dict, seed: str | None = None) -> dict:
    """Parse (already validated by the caller or seed), store the file in GridFS and upsert the log rows."""
    await _lazy_indexes()
    rows = parsers.parse(eq.get("model"), name, data)
    serial = eq["serial_no"]
    uid = new_id("mup")
    ref = await files.save(SimpleNamespace(filename=name, content_type=ctype), user=user, module="service",
                           entity="machine_upload", entity_id=uid, kind="machine_data", company_id=eq.get("company_id"),
                           allowed={ctype}, max_bytes=MAX_FILE, data=data)
    t = now()
    extra = {"seed": seed} if seed else {}
    ops = [UpdateOne({"serial_no": serial, "at": r["at"]},
                     {"$setOnInsert": {"_id": new_id("mlg"), "serial_no": serial, "upload_id": uid,
                                       "company_id": eq.get("company_id"), **r, "created_at": t, **extra}}, upsert=True)
           for r in rows]
    res = await db.machine_logs.bulk_write(ops, ordered=False)
    up = {"_id": uid, "serial_no": serial, "company_id": eq.get("company_id"), "customer_code": eq.get("customer_code"),
          "model": eq.get("model"), "parser": parsers.model_key(eq.get("model")), "source": source, "file": ref,
          "rows": len(rows), "new_rows": res.upserted_count, "from": rows[0]["at"], "to": rows[-1]["at"],
          "uploaded_by": actor(user), "at": t, **extra}
    await db.machine_uploads.insert_one(up)
    await audit.log(user, "machine.data_uploaded", "machine", serial,
                    after={"upload_id": uid, "rows": len(rows), "new_rows": res.upserted_count, "source": source},
                    company_id=eq.get("company_id"))
    return up


# ---------- API ----------

def _row(eq: dict, h: dict | None) -> dict:
    h = finite(h or {})
    return {"serial_no": eq["serial_no"], "model": eq.get("model"), "customer_code": eq.get("customer_code"),
            "customer_name": h.get("customer_name"), "company_id": eq.get("company_id"),
            "risk": h.get("risk") or "unknown", "score": h.get("score") or 0,
            "reason": h.get("reason") or "No data yet", "reasons": h.get("reasons") or [], "latest": h.get("latest"),
            "last_upload_at": h.get("last_upload_at"), "has_data": bool(h.get("has_data")),
            "onsite_needed": (h.get("last_diagnosis") or {}).get("onsite_needed")}


@router.get("/machines")
async def fleet(user: dict = Depends(require("service")), risk: str | None = None, company_id: str | None = None,
                q: str | None = Query(None, max_length=80), limit: int = Query(200, le=500)):
    """Machines with uploaded data, worst first; `q` searches the whole installed base by serial, model or customer."""
    scope = scope_filter(user)
    if company_id:
        common_ok = "*" in (user.get("company_ids") or []) or company_id in (user.get("company_ids") or [])
        if not common_ok:
            raise HTTPException(403, f"You don't have access to {company_id}")
        scope = {**scope, "company_id": company_id}
    if q:
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        codes = await db.customers.distinct("code", {"name": rx})
        eqs = [e async for e in db.installed_equipment.find({**scope, "$or": [
            {"serial_no": rx}, {"model": rx}, {"customer_code": {"$in": codes[:200]}}, {"customer_code": rx}]}).limit(50)]
        hs = {h["_id"]: h async for h in db.machine_health.find({"_id": {"$in": [e["serial_no"] for e in eqs]}})}
        names = {c["code"]: c["name"] async for c in
                 db.customers.find({"code": {"$in": list({e.get("customer_code") for e in eqs})}}, {"code": 1, "name": 1})}
        items = [{**_row(e, hs.get(e["serial_no"])), "customer_name": names.get(e.get("customer_code"))} for e in eqs]
        if risk:
            items = [i for i in items if i["risk"] == risk]
    else:
        f = {**scope, "test": {"$ne": True}, **({"risk": risk} if risk else {})}  # test machines only by search
        hs = [h async for h in db.machine_health.find(f).sort("score", -1).limit(limit)]
        items = [{**_row(h, h)} for h in hs]
    items.sort(key=lambda i: (RISK_ORDER.get(i["risk"], 9), -i["score"]))
    real = {**scope, "test": {"$ne": True}}
    counts = Counter([h["risk"] async for h in db.machine_health.find(real, {"risk": 1})])
    remote = await db.machine_health.count_documents({**real, "last_diagnosis.onsite_needed": False})
    diagnosed = await db.machine_health.count_documents({**real, "last_diagnosis": {"$exists": True}})
    return {"items": items, "total": len(items),
            "summary": {"machines": sum(counts.values()), "high": counts.get("high", 0),
                        "medium": counts.get("medium", 0), "low": counts.get("low", 0),
                        "diagnosed": diagnosed, "remote_resolvable": remote},
            "supported_models": parsers.supported()}


@router.get("/machines/{serial}")
async def machine_detail(serial: str, user: dict = Depends(require("service"))):
    eq = await machine(serial, user)
    h = await refresh_health(eq)
    uploads = [{**{k: v for k, v in u.items() if k != "_id"}, "id": u["_id"]} async for u in
               db.machine_uploads.find({"serial_no": serial}).sort("at", -1).limit(20)]
    contract = await common.active_contract(eq.get("customer_code"), serial)
    pm = await db.pm_schedules.find_one({"serial_no": serial}, {"next_due": 1, "last_done": 1})
    saved = await db.machine_health.find_one({"_id": serial}, {"last_diagnosis": 1}) or {}
    eqo = {k: v for k, v in eq.items() if k != "_id"}
    return finite({"machine": {**eqo, "id": eq["_id"], "customer_name": h["customer_name"]},
            "model_key": parsers.model_key(eq.get("model")), "parser_supported":
                parsers.model_key(eq.get("model")) in parsers.supported(), "supported_models": parsers.supported(),
            "health": {k: h[k] for k in ("risk", "score", "reason", "reasons", "has_data")},
            "latest": h["analysis"].get("latest"), "uploads": uploads,
            "contract": {"id": contract["_id"], "number": contract.get("number"), "end": contract.get("end"),
                         "tier": contract.get("tier")} if contract else None,
            "pm": {"next_due": pm.get("next_due"), "last_done": pm.get("last_done")} if pm else None,
            "last_diagnosis": saved.get("last_diagnosis")})


@router.post("/machines/{serial}/data")
async def upload_data(serial: str, file: UploadFile = File(...), source: str = Form("usb"),
                      user: dict = Depends(require("service", "create"))):
    """MAI-01 / INT-08: a machine export from USB or the equipment interface, read by the model's parser."""
    await _lazy_indexes()
    eq = await machine(serial, user)
    if source not in SOURCES:
        raise HTTPException(400, f"source must be one of {', '.join(SOURCES)}")
    name = file.filename or "machine-data.csv"
    ctype = (file.content_type or "application/octet-stream").split(";")[0].strip()
    if ctype not in CSV_TYPES and not name.lower().endswith((".csv", ".txt", ".log")):
        raise HTTPException(415, "Upload the machine's CSV export")
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file")
    if len(data) > MAX_FILE:
        raise HTTPException(413, f"File is over {MAX_FILE // (1024 * 1024)} MB")
    try:
        rows = parsers.parse(eq.get("model"), name, data)
    except parsers.UnsupportedModel as e:
        raise HTTPException(422, str(e))
    except parsers.ParseError as e:
        raise HTTPException(422, f"Could not read the file: {e}")
    if not rows:
        raise HTTPException(422, "No data rows in the file")
    up = await ingest(eq, name, ctype, data, source, user)
    h = await refresh_health(eq)
    return {**{k: v for k, v in up.items() if k != "_id"}, "id": up["_id"],
            "health": {k: h[k] for k in ("risk", "score", "reason", "reasons")}}


@router.get("/machines/{serial}/analysis")
async def machine_analysis(serial: str, days: int = Query(30, ge=1, le=365), user: dict = Depends(require("service"))):
    eq = await machine(serial, user)
    a = await analyze(eq, days)
    return finite({k: v for k, v in a.items() if k != "thresholds"} | {"thresholds": a["thresholds"]})


class DiagnosisIn(BaseModel):
    ticket_id: str | None = None
    days: int = Field(30, ge=1, le=365)


@router.post("/machines/{serial}/diagnosis")
async def machine_diagnosis(serial: str, body: DiagnosisIn | None = None,
                            user: dict = Depends(require("service", "edit"))):
    body = body or DiagnosisIn()
    eq = await machine(serial, user)
    ticket = None
    if body.ticket_id:
        ticket = await common.get_ticket(body.ticket_id, user)
        if ticket.get("serial_no") and ticket["serial_no"] != serial:
            raise HTTPException(400, f"Ticket {ticket.get('number')} is for machine {ticket['serial_no']}")
    res = await diagnose(eq, user, ticket=ticket, days=body.days)
    await audit.log(user, "machine.diagnosed", "machine", serial,
                    after={"onsite_needed": res["onsite_needed"], "outcome": res["outcome"],
                           "ticket_id": body.ticket_id}, company_id=eq.get("company_id"))
    return res


@router.get("/machines/{serial}/prediction")
async def machine_prediction(serial: str, user: dict = Depends(require("service"))):
    eq = await machine(serial, user)
    return await prediction(eq, await analyze(eq))


@router.get("/machines/{serial}/recommendations")
async def machine_recommendations(serial: str, user: dict = Depends(require("service"))):
    eq = await machine(serial, user)
    a = await analyze(eq)
    return await recommendations(eq, a, await prediction(eq, a))
