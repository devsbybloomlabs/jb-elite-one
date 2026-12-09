"""Deterministic mock for the P7 forecasting slice (forecast_shortfall, FCT-05).

Reads the facts block built by modules/intel/forecast.facts_text and copies figures and record IDs from it; it never
invents a record. Per rep with a gap: push the two biggest deals, follow up the oldest stale quotation, offer one
cross-sell."""

import re

REP_RX = re.compile(r"^REP (\S+) \| (.+?) \| target (PHP [\d,]+) \| most likely (PHP [\d,]+) \| gap (PHP [\d,]+)$")
DEAL_RX = re.compile(r"^- DEAL (\S+) \| (\S+) \| (.+?) \| (PHP [\d,]+) \| (\d+)% \| (\S+)$")
QUOTE_RX = re.compile(r"^- QUOTE (\S+) \| (\S+) \| (.+?) \| (PHP [\d,]+) \| sent (\S+) \| (\S+)$")
CROSS_RX = re.compile(r"^- CROSS (\S+) \| (.+?) \| (\w+) \| (PHP [\d,]+) \| (\S+)$")
CROSS_WORDS = {"replacement": "machine replacement", "kit": "conversion kits", "spares": "spare parts",
               "contract": "a service contract"}


def shortfall(prompt: str) -> dict:
    reps, cur = [], None
    for line in prompt.splitlines():
        line = line.strip()
        m = REP_RX.match(line)
        if m:
            cur = {"rep_id": m.group(1), "name": m.group(2), "target": m.group(3), "likely": m.group(4),
                   "gap": m.group(5), "deals": [], "quotes": [], "cross": []}
            reps.append(cur)
            continue
        if not cur:
            continue
        if (m := DEAL_RX.match(line)):
            cur["deals"].append(m.groups())
        elif (m := QUOTE_RX.match(line)):
            cur["quotes"].append(m.groups())
        elif (m := CROSS_RX.match(line)):
            cur["cross"].append(m.groups())
    out = []
    for r in reps:
        if r["gap"] == "PHP 0":
            continue
        actions = []
        for oid, num, cust, value, pct, link in r["deals"][:2]:
            actions.append({"kind": "push_deal", "text": f"Push {num} with {cust} ({value}, {pct}% likely) to a PO",
                            "ref_type": "opportunity", "ref_id": oid, "label": f"{num} {cust}", "link": link})
        for qid, num, cust, value, sent, link in r["quotes"][:1]:
            actions.append({"kind": "follow_up_quote",
                            "text": f"Follow up quotation {num} with {cust} ({value}, sent {sent})",
                            "ref_type": "quotation", "ref_id": qid, "label": f"{num} {cust}", "link": link})
        for key, cust, typ, value, link in r["cross"][:1]:
            actions.append({"kind": "cross_sell",
                            "text": f"Offer {CROSS_WORDS.get(typ, typ)} to {cust} (about {value})",
                            "ref_type": "cross_sell", "ref_id": key, "label": f"{cust}: {typ}", "link": link})
        lead = f"{r['name']} is {r['gap']} short of the {r['target']} target (most likely {r['likely']})."
        out.append({"rep_id": r["rep_id"], "summary": lead + (" Recommended: " + "; ".join(a["text"] for a in actions)
                                                               + "." if actions else " No open deals to push yet."),
                    "actions": actions})
    short = len(out)
    summary = ((f"{short} reps are forecast below target." if short != 1 else "1 rep is forecast below target.") if short else "Every rep is forecast at or above target.")
    return {"summary": summary, "reps": out, "confidence": 0.85}
