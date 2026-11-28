"""Deterministic stand-in for the model, used when AI_PROVIDER is not claude (tests, CI, offline demos).

The rules are deliberately simple keyword and regex matches. They give the same answer every time, so the
API and E2E suites can assert on outcomes; the real model handles the long tail.
"""

import re
from datetime import date, datetime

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


def structured(task: str, prompt: str) -> dict:
    if task == "categorize_message":
        return categorize(prompt)
    if task == "rfq_extract":
        return rfq_extract(prompt)
    if task == "supplier_update_extract":
        return supplier_update(prompt)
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
    ref = _field(prompt, "Reference") or "your order"
    status = _field(prompt, "Order status")
    ref_line = f"Order {ref} is currently {status}. " if status else ""
    has_ref = bool(_field(prompt, "Reference"))
    quote_line = (f"We have prepared quotation {ref} and will send it to you shortly. " if has_ref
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
    if re.search(r"not working|broken|problem|issue|error|jam|alarm|fault|down", low):
        return pick("create_ticket", {"subject": said[:80], "description": said[:1000],
                                      "priority": "high" if re.search(r"down|urgent|stopp", low) else "normal"})
    if re.search(r"\bquot|\bprice", low) and (ents["qt_numbers"] or "status" in low or "quote" in low):
        return pick("quote_status", {"reference": (ents["qt_numbers"] or [""])[0]})
    if re.search(r"order|deliver|ship|status|eta|where", low):
        return pick("order_status", {"reference": (ents["so_numbers"] or [""])[0]})
    return {"tool": None, "input": {}, "text": "Thanks for reaching out. Could you tell me which order or quotation "
                                               "this is about, or describe the issue with your equipment?"}
