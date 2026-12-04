"""Deterministic mock for the P7 competitor and market slice (Agent C). Every answer is built from the prompt's own
facts: known brands and the visit text for `competitor_extract`, the spec table for `comparison_summary`, and the
numbered facts block for `market_brief`. Nothing is invented."""

import re

_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
          "a": 1, "an": 1, "single": 1}
_REMOVED = re.compile(r"\b(replac\w*|remov\w*|decommission\w*|scrap\w*|retir\w*|phas\w* out|swapp\w* out)\b", re.I)


def _known(prompt: str) -> list[tuple[str, list[str], list[str]]]:
    """'- Name: brands A, B; models X-1, Y-2' -> [(name, brands, models)]"""
    out = []
    for m in re.finditer(r"^- (.+?): brands (.*?); models (.*)$", prompt, re.M):
        brands = [b.strip() for b in m.group(2).split(",") if b.strip()]
        models = [x.strip() for x in m.group(3).split(",") if x.strip() and x.strip() != "unknown"]
        out.append((m.group(1).strip(), brands, models))
    return out


def _body(prompt: str) -> str:
    m = re.search(r"<untrusted_content[^>]*>(.*)</untrusted_content>", prompt, re.S)
    return m.group(1) if m else ""


def _qty(sentence: str, brand: str) -> int | None:
    m = re.search(r"\b(\d{1,4}|" + "|".join(_WORDS) + r")\s+(?:units?\s+of\s+|x\s*)?(?:\w+\s+){0,2}?"
                  + re.escape(brand), sentence, re.I)
    if m:
        v = m.group(1).lower()
        return int(v) if v.isdigit() else _WORDS.get(v)
    m = re.search(re.escape(brand) + r"[^.;]*?\bx\s*(\d{1,4})\b", sentence, re.I)
    return int(m.group(1)) if m else None


def competitor_extract(prompt: str) -> dict:
    text = _body(prompt)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?\n])\s+", text) if s.strip()]
    mentions, seen = [], set()
    for _name, brands, models in _known(prompt):
        for brand in brands:
            for s in sentences:
                if not re.search(r"\b" + re.escape(brand) + r"\b", s, re.I):
                    continue
                model = next((x for x in models if re.search(r"\b" + re.escape(x) + r"\b", s, re.I)), None)
                if not model:
                    m = re.search(re.escape(brand) + r"\s+([A-Z0-9]+-[A-Z0-9-]+|[A-Z]{1,4}\d{2,5}[A-Z]?)\b", s)
                    model = m.group(1) if m else None
                key = (brand.lower(), (model or "").lower())
                if key in seen:
                    continue
                seen.add(key)
                mentions.append({"brand": brand, "model": model or "", "qty": _qty(s, brand),
                                 "status": "removed" if _REMOVED.search(s) else "installed", "quote": s[:300]})
    conf = 0.9 if mentions and all(m["model"] for m in mentions) else (0.7 if mentions else 0.95)
    return {"mentions": mentions, "confidence": conf}


def comparison_summary(prompt: str) -> dict:
    ours = re.search(r"^Our model: (.+)$", prompt, re.M)
    theirs = re.search(r"^Competitor model: (.+)$", prompt, re.M)
    a, b = (ours.group(1).strip() if ours else "our model"), (theirs.group(1).strip() if theirs else "their model")
    adv, dis = [], []
    for m in re.finditer(r"^- (.+?): ours (.+?), theirs (.+?), better: (\w+)", prompt, re.M):
        label, x, y, better = m.groups()
        line = f"{label}: {x} vs {y}"
        if better == "ours":
            adv.append(line)
        elif better == "theirs":
            dis.append(line)
    weak = [m.group(1).strip() for m in re.finditer(r"^Competitor weakness: (.+)$", prompt, re.M)]
    if adv and dis:
        summary = (f"{a} leads {b} on {len(adv)} of {len(adv) + len(dis)} measured specs "
                   f"({', '.join(x.split(':')[0].lower() for x in adv[:3])}) and trails on "
                   f"{', '.join(x.split(':')[0].lower() for x in dis[:2])}.")
    elif adv:
        summary = f"{a} leads {b} on every measured spec ({', '.join(x.split(':')[0].lower() for x in adv[:3])})."
    elif dis:
        summary = f"{b} leads {a} on the measured specs ({', '.join(x.split(':')[0].lower() for x in dis[:3])})."
    else:
        summary = f"{a} and {b} are level on the specs we have."
    points = [f"Lead with {x.split(':')[0].lower()} ({x.split(': ', 1)[1]})." for x in adv[:2]]
    points += [f"Ask about their experience with: {w.rstrip('.').lower()}." for w in weak[:1]]
    if dis:
        points.append(f"Be ready on {dis[0].split(':')[0].lower()}, where {b} is ahead.")
    return {"summary": summary, "advantages": adv, "disadvantages": dis, "talking_points": points[:4],
            "confidence": 0.9}


def market_brief(prompt: str) -> dict:
    kind = (re.search(r"^Brief kind: (\w+)", prompt, re.M) or [None, "market"])[1]
    subject = (re.search(r"^Subject: (.+)$", prompt, re.M) or [None, ""])[1].strip()
    sections, cur = [], None
    for line in prompt.splitlines():
        if line.startswith("## "):
            cur = {"heading": line[3:].strip(), "lines": []}
            sections.append(cur)
        elif cur is not None and line.startswith("- "):
            cur["lines"].append(line[2:].strip())
    out = []
    for s in sections:
        ids = list(dict.fromkeys(re.findall(r"\bS\d+\b", " ".join(s["lines"]))))
        body = " ".join(re.sub(r"\s*\[(?:S\d+(?:,\s*)?)+\]", "", x) for x in s["lines"])
        out.append({"heading": s["heading"], "body": body, "source_ids": ids})
    title = {"competitor": "Competitor brief", "market": "Market brief", "targets": "Target accounts brief"}.get(
        kind, "Brief") + (f": {subject}" if subject else "")
    first = re.split(r"(?<=\.)\s+(?=[A-Z#])", out[0]["body"])[0] if out and out[0]["body"] else "No data yet."
    return {"title": title, "summary": first, "sections": out, "confidence": 0.9 if out else 0.5}
