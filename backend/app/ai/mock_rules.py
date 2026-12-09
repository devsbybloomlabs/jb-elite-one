"""Deterministic stand-in for the model, used when AI_PROVIDER is not claude (tests, CI, offline demos).

The rules are deliberately simple keyword and regex matches. They give the same answer every time, so the
API and E2E suites can assert on outcomes; the real model handles the long tail.
"""

import re
from datetime import datetime

SKU_RX = re.compile(r"\b([A-Z]{2,4}-[A-Z0-9]{2,6}(?:-[A-Z0-9]{2,6})?)\b")
DOC_RX = {
    "po_numbers": re.compile(r"\bPO-[A-Z]{2}-\d{4}-\d{4}\b"),
    "so_numbers": re.compile(r"\bSO-[A-Z]{2}-\d{4}-\d{4}\b"),
    "qt_numbers": re.compile(r"\bQT-[A-Z]{2}-\d{4}-\d{4}\b"),
}
DOC_PREFIXES = ("PO-", "SO-", "QT-", "PR-", "GR-", "SHP-")

CATEGORY_WORDS = [
    ("spam", r"unsubscribe|lottery|you have won|crypto|click here to claim|limited time offer"),
    ("complaint", r"complain|defect|damaged|broken|unacceptable|disappointed|faulty|not working|wrong item"),
    ("invoice", r"\binvoice\b|remittance|statement of account|\bsoa\b|payment advice|proof of payment"),
    ("order_status", r"status of (our|my) order|where is (our|my)|tracking|\beta\b|when will .* (arrive|ship)|delivery date"),
    ("rfq", r"\brfq\b|quotation|quote|price for|pricing for|please price|request for quot"),
]


CAT_NAMES = {"rfq": "RFQ", "order_status": "Order status", "supplier_update": "Supplier update", "complaint": "Complaint",
             "invoice": "Invoice", "general": "General", "spam": "Spam"}


def _strip_doc_numbers(text: str) -> str:
    for rx in DOC_RX.values():
        text = rx.sub(" ", text)
    return text


def entities(text: str) -> dict:
    out = {k: sorted(set(rx.findall(text))) for k, rx in DOC_RX.items()}
    out["skus"] = sorted({s for s in SKU_RX.findall(_strip_doc_numbers(text)) if not s.startswith(DOC_PREFIXES)})
    return out


def _field(prompt: str, name: str) -> str:
    m = re.search(rf"^{name}:[ \t]*(.*)$", prompt, re.M)
    return m.group(1).strip() if m else ""


def categorize(prompt: str) -> dict:
    sender_type = _field(prompt, "Sender type")
    ents = entities(prompt)
    low = prompt.lower()
    category, confidence = "general", 0.55
    if sender_type == "supplier" and (ents["po_numbers"] or re.search(r"delay|ship|dispatch|revised|new date|ready", low)):
        category, confidence = "supplier_update", 0.9 if ents["po_numbers"] else 0.7
    else:
        for cat, pattern in CATEGORY_WORDS:
            if re.search(pattern, low):
                category, confidence = cat, 0.9
                break
        if category == "rfq" and not ents["skus"]:
            confidence = 0.7
    priority = "high" if category == "complaint" or re.search(r"urgent|asap|line down|production stop", low) else "normal"
    subject = _field(prompt, "Subject")
    return {"category": category, "confidence": confidence, "priority": priority,
            "summary": f"{CAT_NAMES[category]}: {subject or 'no subject'}"[:200],
            "entities": ents}


_QTY_AFTER = re.compile(r"^\s*[-:,(]?\s*(?:(?:qty|quantity)\s*[:=]?\s*(\d{1,5})|x\s*(\d{1,5})|(\d{1,5})\s*(?:pcs|pc|units?|ea|sets?|packs?)\b)", re.I)
_QTY_BEFORE = re.compile(r"(\d{1,5})\s*(?:x|pcs|pc|units?|ea|sets?|packs?)?\s*(?:of\s+)?$", re.I)
_TEXT_LINE = re.compile(r"(\d{1,5})\s*(?i:pcs|units?|sets?|packs?)\s+(?:of\s+)?([a-z][a-z0-9 /-]{3,40}?)(?=\s+and\b|[.,;\n]|$)")


def rfq_extract(prompt: str) -> dict:
    body = _strip_doc_numbers(prompt)
    lines, seen = [], set()
    for m in SKU_RX.finditer(body):
        sku = m.group(1)
        if sku in seen or sku.startswith(DOC_PREFIXES):
            continue
        seen.add(sku)
        after = _QTY_AFTER.search(body[m.end(): m.end() + 25])
        before = _QTY_BEFORE.search(body[max(0, m.start() - 20): m.start()])
        qty = next((int(g) for g in (after.groups() if after else ()) if g), None) or (int(before.group(1)) if before else 1)
        lines.append({"item": sku, "qty": qty, "matched_by": "sku"})
    # free-text lines like "20 pcs of suction cups" (no SKU): kept so the catalog matcher or a person can place them
    for m in _TEXT_LINE.finditer(body):
        text = m.group(2).strip()
        if SKU_RX.search(text) or text != text.lower():
            continue
        lines.append({"item": text, "qty": int(m.group(1)), "matched_by": "text"})
    confidence = 0.9 if lines and all(ln["matched_by"] == "sku" for ln in lines) else (0.6 if lines else 0.3)
    currency = next((c for c in ("USD", "PHP", "THB", "SGD") if c in prompt), None)
    return {"lines": lines, "confidence": confidence, "currency": currency,
            "notes": "" if lines else "No items found in the request"}


_DATE_FORMATS = ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y")


def _find_date(text: str) -> str | None:
    m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if m:
        return m.group(1)
    for m in re.finditer(r"\b([A-Z][a-z]{2,8} \d{1,2}, 20\d{2}|\d{1,2} [A-Z][a-z]{2,8} 20\d{2})\b", text):
        for fmt in _DATE_FORMATS:
            try:
                return datetime.strptime(m.group(1), fmt).date().isoformat()
            except ValueError:
                continue
    return None


def supplier_update(prompt: str) -> dict:
    pos = DOC_RX["po_numbers"].findall(prompt)
    committed = _find_date(prompt)
    conf = 0.92 if pos and committed else (0.65 if pos else 0.3)
    note = re.sub(r"\s+", " ", _field(prompt, "Subject") or "Supplier email")[:200]
    return {"po_number": pos[0] if pos else None, "committed_date": committed, "confidence": conf, "note": note}


QTY_SKU_RX = re.compile(r"(\d+)\s*(?:units?|pcs|pieces|sets?|x)?\s*(?:of\s+)?([A-Z]{2,4}-[A-Z0-9]{2,6}(?:-[A-Z0-9]{2,6})?)\b")
VISIT_WORDS = {
    "opportunity": r"quot|price|pricing|proposal",
    "logistics": r"deliver|shipment|shipping|dispatch|tracking",
    "task": r"follow up|follow-up|call |send |demo|visit again|remind",
    "forecast": r"budget|next quarter|next month|next year|plan(?:ned|s)? to buy|forecast",
}


def _transcript(prompt: str) -> str:
    m = re.search(r"<untrusted_content[^>]*>(.*?)</untrusted_content>", prompt, re.S)
    return (m.group(1) if m else prompt).strip()


def _items(sentence: str) -> list[dict]:
    found = [{"sku": sku, "qty": int(q)} for q, sku in QTY_SKU_RX.findall(sentence)]
    seen = {i["sku"] for i in found}
    found += [{"sku": s, "qty": 1} for s in SKU_RX.findall(_strip_doc_numbers(sentence))
              if s not in seen and not s.startswith(DOC_PREFIXES)]
    return found


def visit_minutes(prompt: str) -> dict:
    text = _transcript(prompt)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    actions, opps, forecast = [], [], []
    for s in sentences:
        low = s.lower()
        if re.search(VISIT_WORDS["opportunity"], low) and _items(s):
            opps.append({"title": f"Quotation request: {', '.join(i['sku'] for i in _items(s))}"[:120], "items": _items(s),
                         "note": s})
        if re.search(VISIT_WORDS["forecast"], low) and _items(s):
            period = "next_quarter" if "quarter" in low else "next_month" if "month" in low else "next_year" if "year" in low else "this_quarter"
            forecast.append({"items": _items(s), "period": period, "note": s})
        if re.search(VISIT_WORDS["logistics"], low):
            actions.append({"text": s, "kind": "logistics", "due_days": 2})
        elif re.search(VISIT_WORDS["task"], low):
            actions.append({"text": s, "kind": "task", "due_days": 7 if "next week" in low else 3})
    nba = [f"Send the quotation for {', '.join(i['sku'] for i in o['items'])} within 2 days" for o in opps]
    nba += [f"Prepare a proposal for {', '.join(i['sku'] for i in f['items'])} "
            f"before {f['period'].replace('_', ' ')}" for f in forecast]
    due = _field(prompt, "Equipment due")
    if due and due.lower() != "none":
        nba.append(f"Offer replacement or upgrade for equipment due: {due}")
    summary = sentences[0] if sentences else "No notes captured."
    if opps or actions or forecast:
        # SALES-29: counted in words ("1 quotation request, 2 action items"), and only what there is
        counts = [(len(opps), "quotation request"), (len(actions), "action item"), (len(forecast), "forecast signal")]
        summary += " " + ", ".join(f"{n} {w}{'' if n == 1 else 's'}" for n, w in counts if n) + "."
    return {"summary": summary[:600], "discussed": sentences[:8], "decisions": [s for s in sentences if "agreed" in s.lower()],
            "action_items": actions, "opportunities": opps, "forecast": forecast, "next_best_actions": nba,
            "confidence": 0.86 if (opps or actions or forecast) else 0.5}


def finance_insights(prompt: str) -> dict:
    """Summary and actions from the analyst's precomputed flags (figures are copied, never invented)."""
    m_over = re.search(r"Overdue invoices \((\d+)\): (PHP [\d,]+)", prompt)
    m_var = re.search(r"Budget variances over threshold \((\d+)\)", prompt)
    m_cash = re.search(r"Cash: (PHP [\d,-]+) now, lowest (PHP [\d,-]+).*first week below floor: (\S+)", prompt)
    n_over, amt_over = (int(m_over.group(1)), m_over.group(2)) if m_over else (0, "PHP 0")
    n_var = int(m_var.group(1)) if m_var else 0
    parts, actions = [], []
    if n_over:
        parts.append(f"{n_over} invoices are past the overdue threshold, {amt_over} in total.")
        top = re.findall(r"^- (\S+) (.+?): (PHP [\d,]+), (\d+) days overdue", prompt, flags=re.M)
        for num, cust, amt, days in top[:3]:
            actions.append(f"Call {cust} about {num} ({amt}, {days} days overdue)")
    else:
        parts.append("No invoices are seriously overdue.")
    if n_var:
        parts.append(f"{n_var} budget lines are over the variance threshold this month.")
        actions.append("Review the flagged budget lines with each department head")
    if m_cash:
        if m_cash.group(3) != "none":
            parts.append(f"Cash is projected to fall below the floor in the week of {m_cash.group(3)} "
                         f"(lowest {m_cash.group(2)}).")
            actions.append("Chase the largest receivables due before that week and review supplier payment timing")
        else:
            parts.append(f"Cash stays above the floor for the next 13 weeks (now {m_cash.group(1)}).")
    return {"summary": " ".join(parts), "actions": actions[:5], "confidence": 0.9}


# ---------- P5 expenses: receipt OCR and validation ----------
RECEIPT_MERCHANTS = {  # known merchant -> category hint
    "jollibee": "meals_representation", "mcdonald": "meals_representation", "starbucks": "meals_representation",
    "chowking": "meals_representation", "max's": "meals_representation", "restaurant": "meals_representation",
    "cafe": "meals_representation", "grill": "meals_representation", "grab": "transport", "shell": "transport",
    "petron": "transport", "caltex": "transport", "toll": "transport", "taxi": "transport", "bts": "transport",
    "hotel": "travel", "cebu pacific": "travel", "philippine airlines": "travel", "airasia": "travel",
    "lbc": "freight", "dhl": "freight", "fedex": "freight", "national bookstore": "office", "globe": "office",
    "smart": "office", "office warehouse": "office", "seminar": "training", "training": "training",
    "printing": "marketing", "expo": "marketing",
}
CATEGORY_HINTS = [("meals_representation", r"meal|lunch|dinner|breakfast|food|coffee|client entertainment"),
                  ("transport", r"fuel|gasoline|diesel|parking|fare"), ("travel", r"flight|airfare|lodging|room"),
                  ("freight", r"courier|shipping|delivery"), ("office", r"paper|ink|load|internet|supplies"),
                  ("training", r"course|certification|workshop"), ("marketing", r"brochure|banner|booth")]
AMOUNT_RX = re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{3})+(?:\.\d{2})|\d+\.\d{2})(?![\d])")
CURRENCY_RX = [("PHP", r"\bPHP\b|₱|\bPhp\b"), ("THB", r"\bTHB\b|฿|\bBaht\b"), ("SGD", r"\bSGD\b|S\$"),
               ("USD", r"\bUSD\b|US\$")]


def _merchant(text: str) -> str | None:
    low = text.lower()
    for key in sorted(RECEIPT_MERCHANTS, key=len, reverse=True):
        i = low.find(key)
        if i >= 0:
            m = re.match(r"[\w'&. -]+", text[i:])
            name = re.split(r"\s{2,}|\d", m.group(0))[0]
            return re.sub(r"\s+(PHP|THB|SGD|USD|Php|Baht)\b.*$", "", name).strip(" .-_") or key.title()
    m = re.search(r"\b([A-Z][A-Za-z'&]+(?: [A-Z][A-Za-z'&]+)*)\b", text)
    return m.group(1) if m else None


def receipt_ocr(prompt: str) -> dict:
    """Reads the filename and any text the receipt carries, e.g. "Jollibee 1,250.00 2026-11-20"."""
    text = _transcript(prompt).replace("_", " ")
    amounts = [float(a.replace(",", "")) for a in AMOUNT_RX.findall(text)]
    total = max(amounts) if amounts else None
    when = _find_date(text)
    merchant = _merchant(text) if total is not None else None
    cur = next((c for c, rx in CURRENCY_RX if re.search(rx, text)), None)
    m_tax = re.search(r"VAT[^\d]{0,12}(\d{1,3}(?:,\d{3})*\.\d{2})", text, re.I)
    tax = float(m_tax.group(1).replace(",", "")) if m_tax else None
    conf = 0.93 if (total and when and merchant) else 0.62 if total else 0.15
    if re.search(r"blurry|faded|handwritten|torn", text, re.I):
        conf = min(conf, 0.45)
    lines = [{"description": merchant or "Item", "amount": total}] if total else []
    return {"merchant": merchant, "date": when, "total": total, "currency": cur, "tax": tax, "line_items": lines,
            "confidence": conf, "notes": "" if total else "No amount could be read from the receipt"}


def receipt_validation(prompt: str) -> dict:
    merchant = _field(prompt, "Merchant").lower()
    desc = _field(prompt, "Description").lower()
    flags = [f for f in _field(prompt, "Flags").split(",") if f.strip() and f.strip() != "none"]
    cat = next((c for k, c in sorted(RECEIPT_MERCHANTS.items(), key=lambda kv: -len(kv[0])) if k in merchant), None)
    if not cat:
        cat = next((c for c, rx in CATEGORY_HINTS if re.search(rx, f"{merchant} {desc}")), "other")
    conf = 0.5 if flags else (0.9 if cat != "other" else 0.82)
    reasons = [f"Check raised: {f.strip().replace('_', ' ')}" for f in flags] or ["Receipt details are consistent"]
    return {"genuine": not flags, "category": cat, "confidence": conf, "reasons": reasons}


# ---------- P6 service: troubleshooting (SVC-02) and the technical assistant (AI-03) ----------
SYMPTOMS = [  # (pattern, likely cause, [(step, why)])
    (r"jam|stuck|pick|place|suction|vacuum|drop", "Device jam in the pick-and-place path", [
        ("Clear the jammed units and inspect the lane and shuttle for debris or bent devices",
         "Debris and damaged units are the most common jam cause"),
        ("Inspect the suction cups and vacuum pads; replace SPR-SUCTION / SPR-VAC-PAD if cracked or hardened",
         "Worn pads lose vacuum and drop units"),
        ("Measure vacuum at the pick head against the spec", "Low vacuum points to a leak or a failing generator")]),
    (r"temp|thermal|chuck|heat|cold|soak|chiller", "Thermal chuck out of tolerance", [
        ("Compare the chuck set point with a reference probe reading", "Confirms whether the drift is real or a sensor fault"),
        ("Check chiller flow, coolant level and the heater element resistance", "Flow and heater faults cause slow ramps"),
        ("Recalibrate the temperature controller offsets", "Offsets drift after maintenance or power events")]),
    (r"vision|camera|align|offset|orientation", "Vision alignment drift", [
        ("Clean the camera lens and lighting ring", "Dirt changes the image and the measured offsets"),
        ("Run the vision calibration with the golden unit", "Restores the pixel-to-mm mapping"),
        ("Check the camera mount for looseness", "A loose mount shifts every measurement")]),
    (r"home|homing|power|reset|boot|won't start|will not start", "Axis lost its home position after a power event", [
        ("Power-cycle in the documented order and run the homing routine", "Restores the reference positions"),
        ("Check the home sensors and their cabling", "A failed sensor stops homing"),
        ("Check the UPS and the main breaker log", "Repeated power dips point to a supply problem")]),
    (r"contact|yield|pogo|socket|continuity|open.?short", "Worn contactor pins or socket", [
        ("Inspect and clean the contactor; replace PIN-POGO-38 pins that are bent or worn", "Worn pins cause opens and yield loss"),
        ("Check the plunger force and planarity", "Uneven force gives intermittent contact"),
        ("Run a correlation lot against a known-good site", "Separates handler faults from tester faults")]),
    (r"\bplc\b|communicat|tester|interface|gpib|timeout|handshake", "Handler to tester communication fault", [
        ("Check the GPIB/TTL cable and connectors at both ends", "Loose cables cause timeouts"),
        ("Confirm the handler and tester driver settings match", "Mismatched settings break the handshake"),
        ("Review the PLC error log for the first fault", "The first fault usually names the cause")]),
    (r"belt|motor|noise|vibration|grind", "Worn drive belt or motor bearing", [
        ("Inspect the drive belt tension and wear; replace SPR-BELT-TH if frayed", "A slipping belt loses position"),
        ("Listen to each axis motor in manual jog", "Locates a failing bearing")]),
    (r"alarm|error|code|fault", "Handler fault alarm", [
        ("Note the alarm code and look it up in the handler alarm list", "The code narrows the subsystem"),
        ("Reset the alarm once and watch whether it returns", "A recurring alarm needs a site visit")]),
]
GENERIC_STEPS = [("Collect the alarm history and a description of when the problem started", "Narrows the cause"),
                 ("Check for recent changes: kit changeover, maintenance, power events", "Most faults follow a change")]
PAST_FIX_RX = re.compile(r"^- Past fix: (\S+): (.*?) -> (.*)$", re.M)
KB_RX = re.compile(r"^- KB: (.*?) :: (.*)$", re.M)


def _symptoms(text: str) -> list[tuple]:
    low = text.lower()
    return [s for s in SYMPTOMS if re.search(s[0], low)]


def _service_steps(prompt: str, problem: str) -> tuple[list[str], list[dict], float]:
    hits = _symptoms(problem)
    causes = [c for _, c, _ in hits]
    steps = [{"step": f"Try the fix that worked before ({num}): {fix}", "why": f"Same kind of problem: {subj}"}
             for num, subj, fix in PAST_FIX_RX.findall(prompt)[:2]]
    for _, _, ss in hits[:2]:
        steps += [{"step": s, "why": w} for s, w in ss]
    if not hits:
        steps += [{"step": s, "why": w} for s, w in GENERIC_STEPS]
    specific = [h for h in hits if h[1] != "Handler fault alarm"]
    conf = 0.88 if specific else 0.72 if hits else 0.55
    return causes or ["Not clear from the description; an engineer should inspect on site"], steps[:8], conf


def ticket_triage(prompt: str) -> dict:
    problem = f"{_field(prompt, 'Subject')} {_transcript(prompt)}"
    causes, steps, conf = _service_steps(prompt, problem)
    return {"likely_causes": causes, "steps": steps, "confidence": conf}


def technical_assist(prompt: str) -> dict:
    question = _transcript(prompt)
    causes, steps, conf = _service_steps(prompt, question)
    kb = KB_RX.findall(prompt)
    parts = [f"Most likely: {causes[0].rstrip('.')}." if _symptoms(question) else
             "I couldn't pin this down from the description alone."]
    if kb:
        parts.append(f"From {kb[0][0]}: {kb[0][1][:240].strip().rstrip('.')}.")
        conf = min(0.95, conf + 0.05)
    if steps:
        first = steps[0]["step"].rstrip(". ")
        parts.append(f"Start with: {first[0].lower()}{first[1:]}.")
    if not _symptoms(question) and not kb:
        parts.append("An engineer should check it on site.")
    return {"answer": " ".join(parts), "steps": steps, "confidence": conf}


def structured(task: str, prompt: str) -> dict:
    if task == "finance_insights":
        return finance_insights(prompt)
    if task == "categorize_message":
        return categorize(prompt)
    if task == "rfq_extract":
        return rfq_extract(prompt)
    if task == "supplier_update_extract":
        return supplier_update(prompt)
    if task == "visit_minutes":
        return visit_minutes(prompt)
    if task == "clockin_face_check":  # the file name carries the test marker: "mismatch" or "unsure" in it
        low = prompt.lower()
        res = "mismatch" if "mismatch" in low else "unsure" if "unsure" in low else "match"
        return {"result": res, "confidence": {"match": 0.96, "unsure": 0.55, "mismatch": 0.12}[res],
                "note": {"match": "Looks like the same person.", "unsure": "The face is hard to compare.",
                         "mismatch": "This looks like a different person."}[res]}
    if task == "receipt_ocr":
        return receipt_ocr(prompt)
    if task == "receipt_validation":
        return receipt_validation(prompt)
    if task == "ticket_triage":
        return ticket_triage(prompt)
    if task in ("technical_assist", "technical_query"):
        return technical_assist(prompt)
    from app.ai import mock_p7_ceo, mock_p7_forecast, mock_p7_intel, mock_p7_machines  # P7 slices
    p7 = {"forecast_shortfall": mock_p7_forecast.shortfall, "machine_diagnosis": mock_p7_machines.diagnosis,
          "carrier_email": mock_p7_machines.carrier_email, "competitor_extract": mock_p7_intel.competitor_extract,
          "market_brief": mock_p7_intel.market_brief, "comparison_summary": mock_p7_intel.comparison_summary,
          "management_advice": mock_p7_ceo.advice}
    if task in p7:
        return p7[task](prompt)
    raise ValueError(f"mock has no rule for task {task}")


REPLY_TEMPLATES = {
    "rfq": "Thank you for your request. {quote_line}Please let us know if the quantities or delivery location change.",
    "order_status": "Thank you for checking in. {ref_line}We will keep you updated as soon as anything changes.",
    "complaint": "We are sorry to hear about this. Our service team is looking into it now and a named engineer "
                 "will contact you today with next steps.",
    "invoice": "Thank you, we have passed this to our finance team, who will confirm receipt.",
    "supplier_update": "Thank you for the update. We have recorded the new date against {ref}.",
    "general": "Thank you for your message. The right person in our team will get back to you shortly.",
}


def complete(system: str, prompt: str) -> str:
    cat = _field(prompt, "Category") or "general"
    name = _field(prompt, "Sender name") or "there"
    if cat == "collection_reminder":
        days = int(_field(prompt, "Days overdue") or 0)
        lead = (f"a friendly reminder that invoice {_field(prompt, 'Invoice')} for {_field(prompt, 'Amount')} is due on "
                f"{_field(prompt, 'Due date')}" if days < 0 else
                f"a reminder that invoice {_field(prompt, 'Invoice')} for {_field(prompt, 'Amount')} was due on "
                f"{_field(prompt, 'Due date')} and is now {days} days overdue")
        return (f"Dear {name},\n\nThis is {lead}. Could you let us know when we can expect payment? If there is a "
                f"problem with the invoice, reply to this email and we will sort it out.\n\nBest regards,\nJB Elite Finance")
    ref = _field(prompt, "Reference") or "your order"
    status = _field(prompt, "Order status")
    ref_line = f"Order {ref} is currently {status}. " if status else ""
    has_ref = bool(_field(prompt, "Reference"))
    quote_line = (f"We have prepared quotation {ref} and will send it to you shortly. " if has_ref
                  else "A colleague will review your request and follow up shortly. " if _field(prompt, "Quotation status")
                  else "We are preparing your quotation and will send it to you shortly. ")
    body = REPLY_TEMPLATES.get(cat, REPLY_TEMPLATES["general"]).format(ref=ref, ref_line=ref_line, quote_line=quote_line)
    missing = _field(prompt, "Items not quoted")
    if missing:
        body += f"\n\nPlease note: {missing}"
    return f"Dear {name},\n\n{body}\n\nBest regards,\nJB Elite"


def _last_user_text(messages: list[dict]) -> str:
    for m in reversed(messages):
        if m["role"] == "user":
            c = m["content"]
            return c if isinstance(c, str) else " ".join(b.get("text", "") for b in c if isinstance(b, dict))
    return ""


TECH_Q = (r"^\s*(how|what|why|is there a way|can you (tell|explain))\b|\bhow (do|can|should) (i|we)\b"
          r"|troubleshoot|what does .{0,40} mean")
# a technical query must be about equipment; ordinary questions ("office hours", "track my parcel") are not
TECH_TOPIC = (r"handler|machine|equipment|alarm|error|\be-?\d{2,4}\b|jam|vacuum|suction|calibrat|contactor|socket|"
              r"pogo|\bkit\b|chuck|thermal|temperature|pick.?up|pick and place|belt|sensor|plc|vision|uph|yield|"
              r"maintenance|\bpm\b|nozzle|motor|firmware")
NOT_TECH = (r"open a (service )?ticket|send (an |a )?(engineer|technician)|get (an |a )?(engineer|technician)|"
            r"\border|deliver|ship|arriv|track|parcel|\bquot|\bprice|invoice|\bstatus\b|\beta\b|\b(so|qt)-")
# serials like TH-5800-0100979; never the tail of an order or quote number (SO-PH-2026-0832)
SERIAL_RX = re.compile(r"(?<![A-Z0-9-])([A-Z]{2,4}-(?:\d{3,5}-\d{4,}|(?=[A-Z0-9]*\d)[A-Z0-9]{6,12}))\b")


def tool_call(task: str, messages: list[dict], tool_names: list[str]) -> dict:
    """Support agent turn: pick one narrow platform function from the client's words."""
    text = _last_user_text(messages)
    m = re.search(r"<untrusted_content[^>]*>(.*?)</untrusted_content>", text, re.S)
    said = (m.group(1) if m else text).strip()
    low = said.lower()
    ents = entities(said)

    def pick(name: str, args: dict, conf: float = 0.9) -> dict:
        if name not in tool_names:
            return {"tool": None, "input": {}, "text": "I'll pass this to our team, who will reply shortly."}
        return {"tool": name, "input": {**args, "confidence": conf}, "text": ""}

    if re.search(r"\bcancel", low):
        return pick("cancel_order", {"reference": (ents["so_numbers"] or [""])[0]})
    if re.search(r"reschedul|move (the|our) (visit|delivery|appointment)|change (the )?(visit|delivery) date", low):
        return pick("request_reschedule", {"reference": (ents["so_numbers"] or [""])[0],
                                           "requested_date": _find_date(said) or "", "reason": said[:300]})
    if re.search(TECH_Q, low) and re.search(TECH_TOPIC, low) and not re.search(NOT_TECH, low):
        serial = SERIAL_RX.search(said)
        return pick("technical_query", {"question": said[:1000], "serial_no": serial.group(1) if serial else ""})
    if re.search(r"not working|broken|problem|issue|error|jam|alarm|fault|down|open a (service )?ticket|"
                 r"(send|get) (an |a )?(engineer|technician)", low):
        return pick("create_ticket", {"subject": said[:80], "description": said[:1000],
                                      "priority": "high" if re.search(r"down|urgent|stopp", low) else "normal"})
    if re.search(r"\bquot|\bprice", low) and (ents["qt_numbers"] or "status" in low or "quote" in low):
        return pick("quote_status", {"reference": (ents["qt_numbers"] or [""])[0]})
    if re.search(r"order|deliver|ship|status|eta|where|arriv|track", low) or ents["so_numbers"]:
        return pick("order_status", {"reference": (ents["so_numbers"] or [""])[0]})
    return {"tool": None, "input": {}, "text": "Thanks for reaching out. Could you tell me which order or quotation "
                                               "this is about, or describe the issue with your equipment?"}
