"""Deterministic mock for the management advisor (task `management_advice`, CEO-07 / AI-06).

Reads the facts block built by `modules/dashboard/advisor.py` and copies its figures and `[type:id]` references;
it never makes up a number or a record."""

import re

LINE = re.compile(r"^(?P<tag>[A-Z]+) \[(?P<ref>[a-z_]+:[^\]\s]+)\] (?P<text>.+)$")


def _facts(prompt: str) -> tuple[dict[str, str], dict[str, str], dict[str, list[tuple[str, str]]], list[str]]:
    facts, heads, recs = {}, {}, {}
    topics: list[str] = []
    for raw in prompt.splitlines():
        line = raw.strip()
        if line.startswith("Topics:"):
            topics = [t.strip() for t in line[7:].split(",") if t.strip() and t.strip() != "none"]
        elif line.startswith("FACT "):
            key, _, text = line[5:].partition(": ")
            facts[key] = text
        elif line.startswith("HEADLINE ") or line.startswith("GAP "):
            key, _, text = line.partition(": ")
            heads[key] = text
        else:
            m = LINE.match(line)
            if m:
                recs.setdefault(m["tag"], []).append((m["ref"], m["text"]))
    return facts, heads, recs, topics


def _field(text: str, name: str) -> str | None:
    m = re.search(rf"{name} (PHP [\d,\-]+)", text)
    return m.group(1) if m else None


def _target_answer(heads: dict, recs: dict) -> tuple[list[str], list[str]]:
    parts, cited = [], []
    bk = heads.get("HEADLINE bookings", "")
    actual, target, fc = _field(bk, "actual"), _field(bk, "target"), _field(bk, "forecast")
    pace = _field(bk, "pace target to date")
    gap = heads.get("GAP bookings", "")
    ahead = gap.startswith("above")
    if actual and target:
        s = f"Bookings this period are {actual} against a target of {target}"
        if ahead:
            s += f", {gap.replace('above target by', 'ahead by')}."
        else:
            g = re.match(r"(PHP [\d,]+) short of target \(([\d.]+)% reached\)", gap)
            s += f", {g.group(1)} short ({g.group(2)}% reached)." if g else "."
        if pace:
            s += f" The pro-rata target to date is {pace}."
        if fc:
            s += f" The forecast for the period is {fc}."
        parts.append(s)
    elif actual:
        parts.append(f"Bookings this period are {actual}; no target is set for this selection.")
    reps = recs.get("REP", [])
    if reps:
        names = []
        for ref, text in reps:
            name = text.split(":")[0]
            names.append(f"{name} ({_field(text, 'actual')} of {_field(text, 'target')})")
            cited.append(ref)
        parts.append("Behind target: " + ", ".join(names) + ".")
    custs = recs.get("CUSTOMER", [])
    if custs:
        names = []
        for ref, text in custs:
            names.append(f"{text.split(':')[0]} (down {_field(text, 'change').replace('-', '')})")
            cited.append(ref)
        parts.append("Buying less than at the same point last period: " + ", ".join(names) + ".")
    deals = recs.get("DEAL", [])
    if deals:
        names = []
        for ref, text in deals:
            head, _, tail = text.partition(": ")
            names.append(f"{head.split(' (owner')[0]} ({tail})")
            cited.append(ref)
        lead = "Deals that can add to the lead: " if ahead else "Deals that can close the gap: "
        parts.append(lead + "; ".join(names) + ".")
    return parts, cited


def advice(prompt: str) -> dict:
    facts, heads, recs, topics = _facts(prompt)
    if not topics:
        return {"answer": "I couldn't match that question to company data. Ask about sales against target, orders, "
                          "quotations, purchasing, stock, cash and collections, service or competitors.",
                "recommendations": [], "cited": [], "confident": False, "confidence": 0.3}
    parts, cited = [], []
    if "target" in topics:
        p, c = _target_answer(heads, recs)
        q = re.search(r"^Question: (.+)$", prompt, re.M)
        if heads.get("GAP bookings", "").startswith("above") and q and re.search(r"\b(below|short|behind|under|miss)", q.group(1), re.I):
            p.insert(0, "Sales are not below target overall.")  # SVC-07: say so when the question's premise is false
        parts += p
        cited += c
    for t in topics:
        if t in facts and not (t == "sales" and "target" in topics):
            parts.append(facts[t])
    for tag in ("LATE", "OVERDUE", "TICKET", "QUOTE", "PO", "MACHINE", "COMPETITOR"):
        for ref, _text in recs.get(tag, [])[:3]:
            cited.append(ref)
    recommendations = []
    for ref, text in recs.get("DEAL", [])[:2]:
        head = text.split(" (owner")[0]
        owner = re.search(r"\(owner ([^)]+)\)", text)
        recommendations.append({"text": f"Push {head} to a PO this period" + (f" with {owner.group(1)}" if owner else ""),
                                "ref": ref})
    for ref, text in recs.get("REP", [])[:1]:
        recommendations.append({"text": f"Review the pipeline and visit plan with {text.split(':')[0]}", "ref": ref})
    for ref, text in recs.get("LATE", [])[:1]:
        recommendations.append({"text": f"Expedite {text.split(':')[0]} and update the customer", "ref": ref})
    for ref, text in recs.get("OVERDUE", [])[:1]:
        recommendations.append({"text": f"Call {text.split(':')[0].split(' ', 1)[-1]} about {text.split(' ')[0]}", "ref": ref})
    for ref, text in recs.get("TICKET", [])[:1]:
        recommendations.append({"text": f"Escalate {text.split(':')[0]}, it is past its SLA", "ref": ref})
    for ref, text in recs.get("QUOTE", [])[:1]:
        recommendations.append({"text": f"Decide on {text.split(':')[0]}, it is waiting for approval", "ref": ref})
    for ref, text in recs.get("CUSTOMER", [])[:1]:
        recommendations.append({"text": f"Schedule a visit to {text.split(':')[0]} to win back volume", "ref": ref})
    if not parts:
        return {"answer": "I don't have figures for that yet.", "recommendations": [], "cited": [], "confident": False,
                "confidence": 0.4}
    return {"answer": " ".join(parts), "recommendations": recommendations[:4], "cited": list(dict.fromkeys(cited)),
            "confident": True, "confidence": 0.9}
