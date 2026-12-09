"""Plain-words view of an AI review item, so the person approving knows what they are approving.

`present(item)` is built when the queue is read, from the stored item plus the records it points at, so items created
before this existed get the same detail. Each action type has a small presenter that returns the pieces; `present`
fills in sensible fallbacks for any action it does not know (including ones added later).
"""

from typing import Any

from app.core.db import db

COLLECTION = {
    "message": ("messages", "Email", "/comms/{id}"),
    "conversation": ("support_conversations", "Teams conversation", "/support/{id}"),
    "quotation": ("quotations", "Quotation", "/sales/quotations/{id}"),
    "invoice": ("invoices", "Invoice", "/finance/sales-invoices/{id}"),
    "order": ("sales_orders", "Sales order", "/logistics/orders/{id}"),
    "ticket": ("tickets", "Service ticket", "/service/tickets/{id}"),
    "claim": ("expense_claims", "Expense claim", "/expenses/claims/{id}"),
    "visit": ("visits", "Field visit", "/field/visits/{id}"),
    "shipment": ("shipments", "Shipment", None),
    "po": ("purchase_orders", "Purchase order", "/purchasing/orders/{id}"),
    "attendance": ("attendance", "Attendance", "/hr/attendance"),
}


def _money(minor: Any, cur: str | None) -> str:
    try:
        return f"{cur or 'PHP'} {int(minor) / 100:,.2f}"
    except (TypeError, ValueError):
        return "an unknown amount"


def _pct(v: Any) -> str:
    try:
        return f"{round(float(v) * 100)}%"
    except (TypeError, ValueError):
        return "unknown"


def _short(text: Any, n: int = 160) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "..."


async def _get(kind: str, rid: Any, fields: dict | None = None) -> dict | None:
    if not rid:
        return None
    coll = COLLECTION[kind][0]
    return await db[coll].find_one({"_id": rid}, fields)


def _src(kind: str, doc: dict | None, label: str, detail: str = "") -> dict | None:
    if not doc:
        return None
    _, nice, link = COLLECTION[kind]
    return {"type": kind, "id": doc["_id"], "kind": nice, "label": label, "detail": detail,
            "link": link.format(id=doc["_id"]) if link else None}


def _customer_src(code: Any, name: Any = None) -> dict | None:
    if not code:
        return None
    return {"type": "customer", "id": code, "kind": "Customer", "label": name or str(code), "detail": str(code),
            "link": f"/sales/customers/{code}"}


def _row(label: str, value: Any) -> dict | None:
    return {"label": label, "value": str(value)} if value not in (None, "") else None


def _clean(xs: list) -> list:
    return [x for x in xs if x]


async def _message(ctx: dict) -> tuple[dict | None, list]:
    m = await _get("message", ctx.get("message_id"), {"from_email": 1, "subject": 1, "body": 1, "sender": 1, "category": 1})
    if not m:
        return None, []
    s = m.get("sender") or {}
    out = [_src("message", m, _short(m.get("subject") or "(no subject)", 90), f"From {m.get('from_email')}"),
           _customer_src(s.get("customer_code"), s.get("customer_name"))]
    return m, _clean(out)


def _who(m: dict | None, fallback: str = "the sender") -> str:
    if not m:
        return fallback
    s = m.get("sender") or {}
    return s.get("customer_name") or s.get("supplier_name") or m.get("from_email") or fallback


async def _p_draft_reply(r, p, ctx):
    m, src = await _message(ctx)
    cat = (m or {}).get("category") or ctx.get("category")
    return {
        "title": f"Send a reply to {_who(m)}" + (f" about \"{_short(m.get('subject'), 60)}\"" if m and m.get("subject") else ""),
        "proposal": {"kind": "text", "label": "The reply the AI wrote", "text": (p or {}).get("text") or ""},
        "editable": {"field": "text", "label": "Edit the reply"},
        "reasons": [f"The email was sorted as: {cat.replace('_', ' ')}"] if cat else [],
        "sources": src,
        "on_approve": "The draft is marked ready on the email. Nothing is sent until someone sends it from the inbox.",
        "on_reject": "The draft is set aside. You can write your own reply from the email.",
    }


async def _reminder_like(r, p, ctx, what: str, extra_src: list):
    p = p or {}
    to = p.get("to")
    return {
        "title": f"Send {what} to {to or 'the customer'}",
        "proposal": {"kind": "text", "label": f"The email, to {to or 'no address on file'}" + (f", subject \"{p['subject']}\"" if p.get("subject") else ""),
                     "text": p.get("body") or ""},
        "editable": {"field": "body", "label": "Edit the email"},
        "reasons": [] if to else ["There is no email address on file for this customer"],
        "sources": extra_src,
        "on_approve": "The email is sent to the customer right away.",
        "on_reject": "No email is sent. The reminder is not retried automatically today.",
    }


async def _p_send_reminder(r, p, ctx):
    q = await _get("quotation", ctx.get("quotation_id"), {"number": 1, "customer_name": 1, "customer_code": 1, "total_minor": 1, "currency": 1, "status": 1})
    out = await _reminder_like(r, p, ctx, f"a follow-up on {q['number']}" if q else "a quotation follow-up",
                               _clean([_src("quotation", q, q["number"], f"{_money(q['total_minor'], q['currency'])}, {q['status']}") if q else None,
                                       _customer_src(q.get("customer_code"), q.get("customer_name")) if q else None]))
    return out


async def _p_collection_reminder(r, p, ctx):
    inv = await _get("invoice", ctx.get("invoice_id"), {"number": 1, "customer_name": 1, "customer_code": 1, "balance_minor": 1, "total_minor": 1, "currency": 1, "due_date": 1})
    what = f"a payment reminder for invoice {inv['number']}" if inv else "a payment reminder"
    out = await _reminder_like(r, p, ctx, what, _clean([
        _src("invoice", inv, inv["number"], f"{_money(inv.get('balance_minor'), inv.get('currency'))} still owed, due {inv.get('due_date')}") if inv else None,
        _customer_src(inv.get("customer_code"), inv.get("customer_name")) if inv else None]))
    return out


async def _p_status_update(r, p, ctx):
    so = await _get("order", ctx.get("sales_order_id"), {"number": 1, "customer_name": 1, "customer_code": 1, "customer_po": 1})
    out = await _reminder_like(r, p, ctx, f"an order update for {so['number']}" if so else "an order update",
                               _clean([_src("order", so, so["number"], f"Customer PO {so.get('customer_po')}") if so else None,
                                       _customer_src(so.get("customer_code"), so.get("customer_name")) if so else None]))
    if ctx.get("reason"):
        out["reasons"] = [f"Why now: {ctx['reason']}"] + out["reasons"]
    return out


async def _p_categorize_message(r, p, ctx):
    m, src = await _message(ctx)
    p = p or {}
    cat = (p.get("category") or "general").replace("_", " ")
    body = ctx.get("body_preview") or (m or {}).get("body") or ""
    return {
        "title": f"File the email from {_who(m, ctx.get('from') or 'an unknown sender')} as \"{cat}\"",
        "proposal": {"kind": "fields", "label": "How the AI would file it",
                     "rows": _clean([_row("Category", cat), _row("Priority", p.get("priority")),
                                     _row("Subject", ctx.get("subject") or (m or {}).get("subject")),
                                     _row("From", ctx.get("from") or (m or {}).get("from_email"))])},
        "quote": {"label": "What the email says", "text": _short(body, 600)} if body else None,
        "editable": None,
        "sources": src,
        "on_approve": "The email is filed under that category and sent to the team that handles it.",
        "on_reject": "The email is filed as general for someone to sort by hand.",
    }


async def _p_draft_quotation(r, p, ctx):
    m, src = await _message(ctx)
    p = p or {}
    lines = p.get("lines") or []
    cust = _customer_src(p.get("customer_code"), (m or {}).get("sender", {}).get("customer_name"))
    rows = []
    for ln in lines:
        sku = ln.get("sku")
        if sku:
            how = "" if ln.get("matched_by") == "sku" else f" (matched from \"{ln.get('item')}\")"
            rows.append({"label": f"{ln.get('qty')} x {sku}{how}", "value": "Will be quoted"})
        else:
            rows.append({"label": f"{ln.get('qty')} x {ln.get('item')}", "value": "Not in the catalog, will be left out"})
    return {
        "title": f"Start a draft quotation for {_who(m, 'a customer')}" if lines else "Read an RFQ the AI could not understand",
        "proposal": {"kind": "fields", "label": "Items the AI found in the email", "rows": rows,
                     "note": f"Currency: {p['currency']}" if p.get("currency") else None} if lines else
                   {"kind": "none", "label": "The AI found nothing it could turn into a quotation."},
        "quote": {"label": "What the customer wrote", "text": _short(ctx.get("notes") or "", 400)} if ctx.get("notes") else None,
        "editable": {"field": "json", "label": "Edit the items"} if lines else None,
        "reasons": [(lambda n: f"{n} item is not in the catalog" if n == 1 else f"{n} items are not in the catalog")(sum(1 for x in lines if not x.get('sku')))] if any(not x.get("sku") for x in lines) else [],
        "sources": _clean(src + [cust] if cust and not any(s["type"] == "customer" for s in src) else src),
        "on_approve": "A draft quotation is created with the matched items and stock is held. It is not sent to the customer.",
        "on_reject": "No quotation is created. The email stays in the inbox for someone to handle.",
    }


async def _p_supplier_update(r, p, ctx):
    m, src = await _message(ctx)
    p = p or {}
    po = await _get("po", p.get("po_id"), {"number": 1})
    if po:
        src = src + [_src("po", po, po["number"])]
    return {
        "title": f"Record a supplier delivery date from {_who(m, 'a supplier')}" + (f" for {po['number']}" if po else ""),
        "proposal": {"kind": "fields", "label": "What would be recorded",
                     "rows": _clean([_row("Purchase order", (po or {}).get("number") or p.get("po_number") or "Not matched to an order"),
                                     _row("Committed delivery date", p.get("committed_date") or "None given"),
                                     _row("Note", p.get("note"))])},
        "editable": None,
        "sources": _clean(src),
        "on_approve": "The supplier's date is saved on the purchase order and the delivery plan is updated.",
        "on_reject": "Nothing is changed on the purchase order.",
    }


async def _p_receipt_ocr(r, p, ctx):
    p = p or {}
    return {
        "title": f"Use the AI's reading of a receipt from {p.get('merchant') or 'an unknown merchant'}",
        "proposal": {"kind": "fields", "label": "What the AI read",
                     "rows": _clean([_row("Merchant", p.get("merchant")), _row("Date", p.get("date")),
                                     _row("Total", f"{p.get('currency') or ''} {p['total']:,.2f}".strip() if isinstance(p.get("total"), (int, float)) else None)])},
        "editable": None, "sources": [],
        "on_approve": "The values are used to fill in the expense claim.",
        "on_reject": "The claimant types the receipt details in by hand.",
    }


async def _p_receipt_validation(r, p, ctx):
    c = await _get("claim", ctx.get("claim_id"), {"number": 1, "merchant": 1, "employee": 1, "original": 1})
    p = p or {}
    checks = ctx.get("checks") or []
    amount = _money((c or {}).get("original", {}).get("amount_minor"), (c or {}).get("original", {}).get("currency")) if c else None
    return {
        "title": f"Clear the AI's flags on expense claim {c['number']}" if c else "Clear the AI's flags on an expense claim",
        "proposal": {"kind": "fields", "label": "What the AI concluded",
                     "rows": _clean([_row("Claim", f"{c['number']}, {c.get('merchant') or 'no merchant'}, {amount}") if c else None,
                                     _row("Suggested category", (p.get("category") or "").replace("_", " ")),
                                     _row("Looks like a genuine business receipt", "Yes" if p.get("genuine") else "No")])},
        "editable": None,
        "reasons": [f"Check raised: {x.replace('_', ' ')}" for x in checks],
        "sources": _clean([_src("claim", c, c["number"], f"{c.get('merchant') or ''} {amount or ''}".strip())]),
        "on_approve": "The flag is cleared and your name is recorded as having verified the receipt. The claim still goes through its normal approval.",
        "on_reject": "The claim is marked as rejected by you for the approvers to see.",
    }


async def _p_ticket_triage(r, p, ctx):
    t = await _get("ticket", ctx.get("ticket_id"), {"number": 1, "subject": 1, "customer_name": 1, "customer_code": 1})
    causes = (p or {}).get("likely_causes") or []
    return {
        "title": f"Show the AI's suggested causes on ticket {t['number']}" if t else "Show the AI's suggested causes on a ticket",
        "proposal": {"kind": "list", "label": "Likely causes the AI suggests",
                     "items": [c if isinstance(c, str) else (c.get("cause") or str(c)) for c in causes]},
        "editable": None,
        "sources": _clean([_src("ticket", t, t["number"], _short(t.get("subject"), 80)) if t else None,
                           _customer_src(t.get("customer_code"), t.get("customer_name")) if t else None]),
        "on_approve": "The suggestions stay visible to the engineer as vetted by a person.",
        "on_reject": "The engineer works the ticket without the AI's suggestions.",
    }


async def _p_false_urgency(r, p, ctx):
    t = await _get("ticket", ctx.get("ticket_id"), {"number": 1, "subject": 1, "customer_name": 1, "customer_code": 1})
    p = p or {}
    h = ctx.get("history") or {}
    reasons = []
    if h.get("urgent"):
        reasons.append(f"This customer marked {h['urgent']} past tickets urgent; {h.get('minor', 0)} turned out to be minor")
    return {
        "title": f"Lower ticket {p.get('number') or (t or {}).get('number') or ''} from {p.get('from', 'urgent')} to {p.get('priority', 'normal')}".replace("  ", " "),
        "proposal": {"kind": "fields", "label": "Proposed change", "rows": []},
        "changes": [{"label": "Priority", "before": str(p.get("from") or "urgent"), "after": str(p.get("priority") or "normal")}],
        "editable": None, "reasons": reasons,
        "sources": _clean([_src("ticket", t, t["number"], _short(t.get("subject"), 80)) if t else None,
                           _customer_src(t.get("customer_code"), t.get("customer_name")) if t else None]),
        "on_approve": "The ticket's priority is lowered and the change is logged on the ticket.",
        "on_reject": "The ticket keeps its priority. Your decision is logged.",
    }


async def _conversation(ctx):
    c = await _get("conversation", ctx.get("conversation_id"), {"client": 1, "sender_name": 1})
    name = ((c or {}).get("client") or {}).get("customer_name") or (c or {}).get("sender_name") or "a client"
    return c, name


async def _p_support_action(r, p, ctx):
    from app.modules.support.agent import ACTION_TEXT
    c, name = await _conversation(ctx)
    p = p or {}
    label = ACTION_TEXT.get(p.get("tool"), str(p.get("tool") or "do something").replace("_", " "))
    args = p.get("input") or {}
    return {
        "title": f"{name} asks the AI to {label.replace('your ', 'their ')}",
        "proposal": {"kind": "fields", "label": "What the client asked for",
                     "rows": [{"label": str(k).replace("_", " ").capitalize(), "value": str(v)} for k, v in args.items() if v not in (None, "")]},
        "editable": None,
        "sources": _clean([_src("conversation", c, f"Teams chat with {name}") if c else None]),
        "on_approve": "The AI carries out the request and tells the client in Teams.",
        "on_reject": "The client is told the team could not approve it and that a colleague will follow up.",
    }


async def _p_technical_query(r, p, ctx):
    c, name = await _conversation(ctx)
    p = p or {}
    src = _clean([_src("conversation", c, f"Teams chat with {name}")])
    if ctx.get("serial_no"):
        src.append({"type": "machine", "id": ctx["serial_no"], "kind": "Machine", "label": ctx["serial_no"], "detail": "",
                    "link": f"/service/machines/{ctx['serial_no']}"})
    return {
        "title": f"Answer {name}'s technical question in Teams",
        "quote": {"label": "The question", "text": p.get("question") or ""},
        "proposal": {"kind": "text", "label": "The AI's answer", "text": p.get("answer") or ""},
        "editable": {"field": "answer", "label": "Edit the answer"},
        "sources": src,
        "on_approve": "The answer is posted to the client in Teams under your name.",
        "on_reject": "The client is told an engineer will follow up.",
    }


async def _p_escalation(r, p, ctx):
    c, name = await _conversation(ctx)
    return {
        "title": f"Take over the Teams conversation with {name}",
        "proposal": {"kind": "none", "label": "The AI could not resolve this and asks a person to take over."},
        "editable": None, "reasons": [],
        "sources": _clean([_src("conversation", c, f"Teams chat with {name}") if c else None]),
        "on_approve": "The conversation is marked as handled by you.",
        "on_reject": "The escalation is dismissed and the conversation stays as it is.",
    }


async def _p_carrier_tracking(r, p, ctx):
    p = p or {}
    ship = await _get("shipment", ctx.get("shipment_id"), {"number": 1, "so_id": 1, "status": 1, "eta": 1})
    m = await _get("message", ctx.get("message_id"), {"from_email": 1, "subject": 1})
    status = str(p.get("status") or "").replace("_", " ")
    src = []
    if ship:
        src.append({"type": "shipment", "id": ship["_id"], "kind": "Shipment", "label": ship["number"], "detail": str(ship.get("status") or "").replace("_", " "),
                    "link": f"/logistics/orders/{ship['so_id']}" if ship.get("so_id") else None})
    if m:
        src.append(_src("message", m, _short(m.get("subject"), 90), f"From {m.get('from_email')}"))
    return {
        "title": f"Mark shipment {(ship or {}).get('number') or ctx.get('shipment') or ''} as {status}".replace("  ", " "),
        "proposal": {"kind": "fields", "label": "What the carrier email says",
                     "rows": _clean([_row("Status", status), _row("Expected arrival", p.get("eta")), _row("Signed for by", p.get("signed_by"))])},
        "changes": [{"label": "Shipment status", "before": str(ship.get("status") or "").replace("_", " "), "after": status}] if ship and ship.get("status") else [],
        "quote": {"label": "What the carrier wrote", "text": _short(ctx.get("body_preview"), 500)} if ctx.get("body_preview") else None,
        "editable": None,
        "sources": src,
        "on_approve": "The shipment is updated." + (" The order is marked delivered and the customer is invoiced." if p.get("status") == "delivered" else ""),
        "on_reject": "The shipment is left as it is.",
    }


async def _p_machine_diagnosis(r, p, ctx):
    p = p or {}
    src = []
    if ctx.get("serial_no"):
        src.append({"type": "machine", "id": ctx["serial_no"], "kind": "Machine", "label": ctx["serial_no"], "detail": "",
                    "link": f"/service/machines/{ctx['serial_no']}"})
    t = await _get("ticket", ctx.get("ticket_id"), {"number": 1, "subject": 1})
    if t:
        src.append(_src("ticket", t, t["number"], _short(t.get("subject"), 80)))
    return {
        "title": f"Publish the AI's diagnosis of machine {p.get('serial_no') or ctx.get('serial_no') or ''}".strip(),
        "proposal": {"kind": "list", "label": "Likely root causes", "items": p.get("root_causes") or [],
                     "note": "The AI thinks an engineer visit is needed." if p.get("onsite_needed") else "The AI thinks this may be fixable remotely."},
        "editable": None, "sources": src,
        "on_approve": "The diagnosis is shown to the service team as checked by a person.",
        "on_reject": "The diagnosis is not used.",
    }


async def _p_forecast_shortfall(r, p, ctx):
    p = p or {}
    rep = await db.users.find_one({"_id": p.get("rep_id")}, {"name": 1})
    acts = p.get("actions") or []
    rows = []
    for a in acts:
        rows.append({"label": str(a.get("kind") or a.get("type") or "Task").replace("_", " ").capitalize(),
                     "value": _short(a.get("title") or a.get("text") or a.get("note") or a.get("ref") or ", ".join(f"{k}: {v}" for k, v in a.items() if v), 140)})
    return {
        "title": f"Create {len(acts)} follow-up task{'s' if len(acts) != 1 else ''} for {(rep or {}).get('name') or 'a sales rep'}",
        "proposal": {"kind": "fields", "label": "Tasks that would be created", "rows": rows},
        "editable": None, "reasons": [], "sources": [],
        "on_approve": "The tasks appear on the rep's task list.",
        "on_reject": "No tasks are created.",
    }


async def _p_competitor_extract(r, p, ctx):
    p = p or {}
    v = await _get("visit", ctx.get("visit_id"), {"number": 1, "customer_name": 1, "customer_code": 1})
    rows = [{"label": str(m.get("brand") or "Competitor"),
             "value": _short(", ".join(str(x) for x in (m.get("model"), m.get("quantity") and f"x{m['quantity']}", m.get("note")) if x) or "mentioned", 140)}
            for m in p.get("mentions") or []]
    return {
        "title": f"Record {len(rows)} competitor mention{'s' if len(rows) != 1 else ''} from visit {(v or {}).get('number') or ''}".replace("  ", " "),
        "proposal": {"kind": "fields", "label": "What the AI picked up from the visit notes", "rows": rows},
        "editable": None,
        "sources": _clean([_src("visit", v, v["number"], v.get("customer_name") or "") if v else None,
                           _customer_src(v.get("customer_code"), v.get("customer_name")) if v else None]),
        "on_approve": "The competitor equipment is added to the customer's record.",
        "on_reject": "Nothing is recorded.",
    }


async def _p_market_brief(r, p, ctx):
    b = await db.market_briefs.find_one({"_id": ctx.get("brief_id")}, {"title": 1, "summary": 1, "sections": 1, "sources": 1})
    p = p or {}
    src = [{"type": "brief", "id": ctx.get("brief_id"), "kind": "Brief", "label": (b or {}).get("title") or p.get("title") or "Market brief", "detail": "", "link": "/intel/briefs"}]
    for s in ((b or {}).get("sources") or [])[:6]:
        if isinstance(s, dict) and s.get("label"):
            src.append({"type": s.get("type") or "record", "id": s.get("id"), "kind": str(s.get("type") or "Record").capitalize(), "label": s["label"], "detail": "", "link": s.get("link")})
    sections = (b or {}).get("sections") or []
    return {
        "title": f"Publish the brief \"{(b or {}).get('title') or p.get('title') or 'Market brief'}\"",
        "proposal": {"kind": "text", "label": "The brief's summary", "text": (b or {}).get("summary") or "",
                     "note": f"{len(sections)} section{'s' if len(sections) != 1 else ''}: " + ", ".join(str(s.get('heading') or s.get('title') or '') for s in sections[:6]) if sections else None},
        "editable": None, "sources": src,
        "on_approve": "The brief is published to the team.",
        "on_reject": "The brief is not published.",
    }


async def _p_management_advice(r, p, ctx):
    recs = p if isinstance(p, list) else []
    return {
        "title": "Share the AI's recommendations with management",
        "quote": {"label": "The question that was asked", "text": ctx.get("question") or ""},
        "proposal": {"kind": "list", "label": "Recommendations", "items": [str(x) for x in recs]},
        "editable": None, "sources": [],
        "on_approve": "The recommendations are marked as checked by a person.",
        "on_reject": "The recommendations are not used.",
    }


async def _p_clockin_face_check(r, p, ctx):
    p = p or {}
    a = await _get("attendance", ctx.get("attendance_id"), {"employee_name": 1, "date": 1, "time_in": 1, "clock_in_geo": 1})
    who = (a or {}).get("employee_name") or "this person"
    geo = (a or {}).get("clock_in_geo") or {}
    t = (a or {}).get("time_in")
    verdict = {"mismatch": "Does not look like the same person", "unsure": "Could not tell"}.get(p.get("result") or ctx.get("result"), "Doubtful")
    return {
        "title": f"Check {who}'s clock-in photo",
        "proposal": {"kind": "photos", "label": "Profile photo and clock-in photo",
                     "images": _clean([
                         {"label": "Profile photo", "path": f"/activity/avatars/{ctx['user_id']}"} if ctx.get("user_id") else None,
                         {"label": "Clock-in photo", "path": f"/hr/attendance/{ctx['attendance_id']}/photo/in"} if ctx.get("attendance_id") else None]),
                     "rows": _clean([_row("AI verdict", verdict), _row("Date", (a or {}).get("date")),
                                     _row("Time", t.strftime("%H:%M") if hasattr(t, "strftime") else None),
                                     _row("Place", geo.get("near") or (f"{geo['lat']:.4f}, {geo['lng']:.4f}" if geo.get("lat") is not None else None)),
                                     _row("AI note", p.get("note"))])},
        "editable": None,
        "sources": _clean([_src("attendance", a, f"Attendance {a.get('date')}", who) if a else None]),
        "on_approve": "The photo is accepted. The attendance row shows the photo check as accepted.",
        "on_reject": "The row is flagged for HR and HR is notified. The clock-in itself stays as it is.",
    }


OFFLINE_WHAT = {"attendance": "Clock-in or clock-out", "activity": "Post", "story": "Post", "comment": "Comment",
                "reaction": "Reaction", "task": "Task ticked done", "visit": "Customer visit", "work_order": "Work order check-in",
                "service_report": "After-work report", "expense_claim": "Expense claim"}


def _local(t) -> str | None:
    """A stored UTC time in Manila time with its day ("Wed 9 Dec, 1:09 AM")."""
    if not t:
        return None
    from datetime import datetime, timezone
    from app.core.dates import TZ
    d = t if isinstance(t, datetime) else datetime.fromisoformat(str(t).replace("Z", "+00:00"))
    d = (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(TZ)
    return d.strftime("%a %-d %b, %-I:%M %p")


async def _p_offline_review(r, p, ctx):
    """P20: something done offline that arrived very late, no longer fit, or changes pay. It is already kept (or held
    as a note); this is a person's check, not an AI proposal."""
    entity = ctx.get("entity") or ""
    rows = _clean([_row("Who", ctx.get("user_name")), _row("What", OFFLINE_WHAT.get(entity, entity.replace("_", " ").capitalize() or None)),
                   _row("Done at", _local(ctx.get("captured_at"))),
                   _row("Reached the server", _local(ctx.get("received_at")))])
    link = ctx.get("link")
    src = [{"type": entity or "record", "id": ctx.get("entity_id"), "kind": OFFLINE_WHAT.get(entity, "Record"),
            "label": "Open the record", "detail": ctx.get("user_name") or "", "link": link}] if link else []
    return {"title": r.get("summary") or "Something done offline needs a look", "framing": "check",
            "proposal": {"kind": "fields", "label": "What happened", "rows": rows},
            "editable": None, "sources": src,
            "on_approve": "Marked as checked. The record stays as it is.",
            "on_reject": "Marked as not right. Correct the record by hand from the link above."}


async def _p_always_human(r, p, ctx):
    return {"title": r.get("summary") or r.get("label") or "A decision that always needs a person",
            "proposal": {"kind": "json", "label": "The AI's proposal", "data": p} if p is not None else {"kind": "none", "label": "No details were attached."},
            "editable": None, "sources": [], "on_approve": "The action goes ahead.", "on_reject": "The action does not go ahead."}


PRESENTERS = {
    "draft_reply": _p_draft_reply, "send_reminder": _p_send_reminder, "collection_reminder": _p_collection_reminder,
    "status_update": _p_status_update, "categorize_message": _p_categorize_message, "draft_quotation": _p_draft_quotation,
    "supplier_update_from_email": _p_supplier_update, "receipt_ocr": _p_receipt_ocr,
    "receipt_validation": _p_receipt_validation, "ticket_triage": _p_ticket_triage, "false_urgency": _p_false_urgency,
    "support_action": _p_support_action, "technical_query": _p_technical_query, "escalation": _p_escalation,
    "carrier_tracking": _p_carrier_tracking, "machine_diagnosis": _p_machine_diagnosis,
    "forecast_shortfall": _p_forecast_shortfall, "competitor_extract": _p_competitor_extract,
    "market_brief": _p_market_brief, "management_advice": _p_management_advice,
    "clockin_face_check": _p_clockin_face_check, "offline_review": _p_offline_review,
}


def rule_text(item: dict) -> dict:
    """Which rule sent this to a person, in words. Old items only have the reason string, so read that."""
    reason = item.get("reason") or ""
    kind = item.get("reason_kind")
    conf, thr = item.get("confidence"), item.get("threshold")
    if not kind:
        if reason.startswith("Always needs"):
            kind = "always_human"
        elif reason.startswith("Set to human"):
            kind = "setting"
        elif reason.startswith("Outside the rulebook"):
            kind = "rulebook"
        elif reason.startswith("Confidence"):
            kind = "confidence"
        else:
            kind = "flagged"
    if kind == "confidence" and thr is None:
        try:
            thr = float(reason.split("below")[-1])
        except ValueError:
            thr = None
    text = {
        "always_human": "This kind of action always needs a person to approve it. That is fixed and cannot be turned off.",
        "setting": "Your admin set this kind of action to need a person's approval.",
        "rulebook": "The AI is not allowed to act alone here because the case is outside its rulebook.",
        "confidence": (f"The AI is {_pct(conf)} sure. It only acts alone at {_pct(thr)} or above." if conf is not None and thr
                       else "The AI was not sure enough to act alone."),
        "flagged": reason or "The AI asked for a person to check this.",
    }[kind]
    return {"kind": kind, "text": text, "detail": None}


def _proposal_fallback(p: Any) -> dict:
    if p is None:
        return {"kind": "none", "label": "No details were attached."}
    if isinstance(p, str):
        return {"kind": "text", "label": "The AI's proposal", "text": p}
    if isinstance(p, dict) and p and all(not isinstance(v, (dict, list)) for v in p.values()):
        return {"kind": "fields", "label": "The AI's proposal",
                "rows": [{"label": str(k).replace("_", " ").capitalize(), "value": str(v)} for k, v in p.items() if v not in (None, "")]}
    return {"kind": "json", "label": "The AI's proposal", "data": p}


async def present(item: dict) -> dict:
    """The `view` block for one review item. Never raises: a missing record just means fewer details."""
    p, ctx = item.get("proposed"), item.get("context") or {}
    fn = PRESENTERS.get(item.get("action")) or _p_always_human
    try:
        v = await fn(item, p, ctx)
    except Exception:  # a presenter must never stop the queue loading
        v = {}
    v = v or {}
    reasons = list(item.get("reasons") or []) + [x for x in v.get("reasons") or [] if x not in (item.get("reasons") or [])]
    stored_src = item.get("sources") or []
    sources = _clean(list(v.get("sources") or []))
    for s in stored_src:
        if not any(x.get("id") == s.get("id") and x.get("type") == s.get("type") for x in sources):
            sources.append(s)
    title = v.get("title") or item.get("summary") or item.get("label") or "AI proposal"
    return {
        "title": title,
        "label": item.get("label"),
        "proposal": v.get("proposal") or _proposal_fallback(p),
        "quote": v.get("quote"),
        "changes": v.get("changes") or [],
        "reasons": reasons,
        "sources": sources,
        "rule": rule_text(item),
        "confidence": item.get("confidence"),
        "threshold": item.get("threshold"),
        "editable": v.get("editable") if "editable" in v else ({"field": "json", "label": "Edit the proposal"} if p is not None else None),
        "framing": v.get("framing") or "ai",  # "check": a person's check (P20 offline items), not an AI proposal
        "on_approve": v.get("on_approve") or "The AI's proposal goes ahead as shown.",
        "on_reject": v.get("on_reject") or "Nothing happens. Your decision is logged.",
    }
