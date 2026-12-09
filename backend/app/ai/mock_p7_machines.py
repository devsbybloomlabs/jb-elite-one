"""Deterministic mock for the machine AI slice (P7, Agent B): `machine_diagnosis` and `carrier_email`.

Both read only the prompt the code built (facts block / email text) and copy figures from it, never inventing them."""

import re


def _due_words(days) -> str:
    """"12 days left" or "1549 days overdue", never a negative count of days left (SVC-16)."""
    try:
        days = int(days)
    except (TypeError, ValueError):
        return "no date"
    return f"{-days} days overdue" if days < 0 else f"{days} days left"


def _field(prompt: str, name: str) -> str:
    m = re.search(rf"^{re.escape(name)}:[ \t]*(.*)$", prompt, re.M)
    return m.group(1).strip() if m else ""


def _num(v: str) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _pipe(line: str) -> dict:
    parts = [p.strip() for p in line.split("|")]
    out = {"_head": parts[0]}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            out[k.strip()] = v.strip()
        else:
            out.setdefault("_extra", []).append(p)
    return out


def diagnosis(prompt: str) -> dict:
    window = _field(prompt, "Window days") or "?"
    drop, drop_th = _num(_field(prompt, "PPJ drop pct")), _num(_field(prompt, "Drop threshold pct")) or 25
    first, second = _field(prompt, "PPJ first half"), _field(prompt, "PPJ second half")
    latest, ppj_min = _num(_field(prompt, "Latest PPJ")), _num(_field(prompt, "PPJ min")) or 2000
    alarms = [_pipe(m) for m in re.findall(r"^Alarm:[ \t]*(.*)$", prompt, re.M)]
    parts = [_pipe(m) for m in re.findall(r"^Part:[ \t]*(.*)$", prompt, re.M)]
    tickets = re.findall(r"^Past ticket:[ \t]*(.*)$", prompt, re.M)
    causes, deterioration, steps, onsite = [], [], [], False
    for a in alarms:
        if a.get("recurring") != "yes":
            continue
        causes.append({"cause": a.get("cause", "Unknown"), "confidence": 0.82,
                       "evidence": f"Alarm {a['_head']} ({a.get('meaning')}) {a.get('count')} times in {window} days"})
        if a.get("remote_fix") and a["remote_fix"] != "none":
            steps.append(a["remote_fix"])
        onsite = onsite or a.get("onsite") == "yes"
    if drop is not None and drop >= drop_th:
        deterioration.append(f"PPJ fell {drop:g}% from {first} to {second} over {window} days")
        worn = sorted([p for p in parts if p.get("risk") == "high"], key=lambda p: p.get("alarm_signal") != "yes")
        if worn:
            causes.append({"cause": f"Wear on {worn[0]['_head']} ({(worn[0].get('_extra') or [''])[0]})",
                           "confidence": 0.7,
                           "evidence": f"{worn[0]['_head']} due {worn[0].get('due')} "
                                       f"({_due_words(worn[0].get('days_left'))}) while PPJ fell {drop:g}%"})
        if not steps:
            onsite = True  # deterioration with no remote fix in the catalogue needs hands on the machine
    if latest is not None and latest < ppj_min:
        deterioration.append(f"Latest PPJ {latest:g} is below the {ppj_min:g} limit")
    if len(tickets) >= 2:
        deterioration.append(f"{len(tickets)} tickets on this machine recently")
    if not causes and not deterioration:
        return {"root_causes": [], "deterioration": [],
                "remote_fix_steps": ["No fault pattern in the data; keep the PM schedule"],
                "onsite_needed": False, "confidence": 0.85}
    return {"root_causes": causes, "deterioration": deterioration, "remote_fix_steps": steps,
            "onsite_needed": onsite, "confidence": 0.86 if causes else 0.6}


STATUS_WORDS = [("exception", r"failed|unable to deliver|not available|exception|returned to sender"),
                ("delivered", r"\bdelivered\b|has been received|signed by"),
                ("out_for_delivery", r"out for delivery|with (our|the) courier for delivery"),
                ("customs", r"customs|clearance"),
                ("at_port", r"arrived at (the )?port|at port|vessel")]
# a tracking number has at least one digit, so "Tracking update for LBC-778812345" reads the number, not "update"
TN_RX = re.compile(r"(?:tracking|waybill|awb|consignment)\s*(?:number|no\.?|#)?\s*[:#]?\s*(?:for\s+|of\s+)?"
                   r"((?=[A-Z-]*\d)[A-Z0-9][A-Z0-9-]{4,})", re.I)
TN_ANY_RX = re.compile(r"\b((?=[A-Z-]*\d)[A-Z]{2,5}-?\d[A-Z0-9-]{4,})\b", re.I)
ETA_RX = re.compile(r"(?:estimated delivery|eta|expected delivery)(?: date)?\s*[:\-]?\s*(\d{4}-\d{2}-\d{2})", re.I)
EVENT_RX = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})\s*[|\-]\s*([^|]+?)\s*[|\-]\s*(.+?)\s*$", re.M)


def _status(text: str) -> str:
    low = text.lower()
    for status, rx in STATUS_WORDS:
        if re.search(rx, low):
            return status
    return "in_transit"


def carrier_email(prompt: str) -> dict:
    subject = _field(prompt, "Subject")
    body = prompt.split("\n\n", 1)[1] if "\n\n" in prompt else prompt
    m = TN_RX.search(f"{subject}\n{body}") or TN_ANY_RX.search(f"{subject}\n{body}")
    tn = m.group(1).upper() if m else ""
    events = [{"at": f"{d}T{t}:00+08:00", "status": _status(desc), "location": loc.strip(), "description": desc.strip()}
              for d, t, loc, desc in EVENT_RX.findall(body)]
    events.sort(key=lambda e: e["at"])
    status = events[-1]["status"] if events else _status(f"{subject}\n{body}")
    eta = ETA_RX.search(body)
    return {"tracking_no": tn, "status": status, "eta": eta.group(1) if eta else None, "events": events,
            "confidence": 0.92 if tn else 0.4}
