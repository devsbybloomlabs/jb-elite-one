"""AI-04 Market Research Analyst (P7, Agent C): stored briefs on a competitor, a market, or the target accounts.

The figures and records come from code (competitor analysis, markets by country, ranked targets) as a facts block
where every line cites a numbered source `[S1]`; `llm.structured("market_brief")` only writes the narrative and
must cite those numbers. Each brief keeps `sources: [{type, id, label, link}]` pointing at the real records, and
passes `gateway.decide("market_brief")` (below the confidence threshold it waits for a sales manager)."""

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import quota
from app.ai import gateway, llm
from app.core import audit
from app.core.dates import day_words, plural
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.common import actor, out
from app.modules.intel import competitors, markets

router = APIRouter()

register(Dataset("market_briefs", "Market research briefs", "market_briefs", "intel",
                 [("at", "Created", "date"), ("kind", "Kind"), ("title", "Title"), ("summary", "Summary"),
                  ("status", "Status"), ("created_by.name", "By")], sort=[("at", -1)]))

KIND_TITLES = {"competitor": "Competitor brief", "market": "Market brief", "targets": "Target accounts brief"}
SCHEMA = {"type": "object", "properties": {
    "title": {"type": "string"}, "summary": {"type": "string"},
    "sections": {"type": "array", "items": {"type": "object", "properties": {
        "heading": {"type": "string"}, "body": {"type": "string"},
        "source_ids": {"type": "array", "items": {"type": "string"}}}, "required": ["heading", "body"]}},
    "confidence": {"type": "number"}}, "required": ["title", "summary", "sections"]}
SYSTEM = ("You are JB Elite's market research analyst. Write a brief for the sales team from the facts block: a "
          "one-sentence summary and one section per '## ' heading in the facts, in plain language. Every section "
          "lists the source tags it used (S1, S2, ...). Copy figures exactly from the facts; never invent figures, "
          "companies or sources.")


class BriefIn(BaseModel):
    kind: str = Field(..., pattern="^(competitor|market|targets)$")
    ref: str | None = Field(None, max_length=80)  # competitor id, or a country code for a market brief


def _money(minor: int | None) -> str:
    return f"PHP {(minor or 0) / 100:,.0f}"


class Facts:
    """Facts block with numbered sources. `cite(source)` returns its tag, reusing tags for the same record."""

    def __init__(self, kind: str, subject: str):
        self.kind, self.subject = kind, subject
        self.sources: list[dict] = []
        self.sections: list[tuple[str, list[str]]] = []

    def cite(self, src: dict) -> str:
        for i, s in enumerate(self.sources, 1):
            if s["type"] == src["type"] and s["id"] == src["id"]:
                return f"S{i}"
        self.sources.append({k: src.get(k) for k in ("type", "id", "label", "link")})
        return f"S{len(self.sources)}"

    def section(self, heading: str, lines: list[str]):
        if lines:
            self.sections.append((heading, lines))

    def text(self) -> str:
        out_lines = [f"Brief kind: {self.kind}", f"Subject: {self.subject}", "Sources:"]
        out_lines += [f"[S{i}] {s['type']} {s['id']}: {s['label']}" for i, s in enumerate(self.sources, 1)]
        for h, lines in self.sections:
            out_lines.append(f"## {h}")
            out_lines += [f"- {x}" for x in lines]
        return "\n".join(out_lines)


async def _competitor_facts(cid: str | None, user: dict) -> Facts:
    if not cid:
        raise HTTPException(422, "Choose a competitor for a competitor brief")
    a = await competitors.analysis(cid, user)
    c = a["competitor"]
    f = Facts("competitor", c["name"])
    tag = f.cite({"type": "competitor", "id": c["id"], "label": c["name"], "link": f"/intel/competitors/{c['id']}"})
    inst = a["installed"]
    lines = [f"{c['name']} (brands {', '.join(c.get('brands') or [])}) has {plural(inst['units'], 'installed unit')} at "
             f"{plural(inst['accounts'], 'account')} we can see [{tag}]."]
    for e in inst["items"][:6]:
        t = f.cite({"type": "competitor_equipment", "id": e["id"],
                    "label": f"{e['customer_name']}: {e['qty']} x {e['brand']} {e['model']}",
                    "link": competitors.account_link(e)})
        lines.append(f"{e['customer_name']} ({e['country']}) runs {e['qty']} x {e['brand']} {e['model']} [{t}].")
    if inst["by_country"]:
        lines.append("Units by country: " + ", ".join(f"{r['country']} {r['units']}" for r in inst["by_country"])
                     + f" [{tag}].")
    f.section("Installed base", lines)
    f.section("Strengths and weaknesses",
              [f"Strength: {s} [{tag}]." for s in a["strengths"]] + [f"Weakness: {w} [{tag}]." for w in a["weaknesses"]])
    perf = [f"Pricing: {a['pricing']} [{tag}]."] if a["pricing"] else []
    if a["performance"]["notes"]:
        perf.append(f"Performance: {a['performance']['notes']} [{tag}].")
    if a["performance"]["replaced_units"]:
        perf.append(f"{plural(a['performance']['replaced_units'], 'of their units', 'of their units')} "
                    f"{'was' if a['performance']['replaced_units'] == 1 else 'were'} removed or replaced at "
                    f"{plural(a['performance']['replaced_accounts'], 'account')} [{tag}].")
    for tk in a["performance"]["tickets"][:3]:
        t = f.cite({"type": "ticket", "id": tk["id"], "label": f"{tk['number']} {tk['subject']}",
                    "link": f"/service/tickets/{tk['id']}"})
        perf.append(f"Service ticket {tk['number']} at {tk['customer_name']}: {tk['subject']} [{t}].")
    f.section("Pricing and performance", perf)
    specs = []
    for s in a["specs"][:4]:
        t = f.cite({"type": "product_spec", "id": s["id"], "label": f"{s['brand']} {s['model']} specs",
                    "link": f"/intel/comparison?theirs={s['model']}"})
        sp = s.get("specs") or {}
        specs.append(f"{s['brand']} {s['model']}: {sp.get('uph', 'n/a')} UPH, {sp.get('temp_range', 'n/a')}, "
                     f"competes with our {s.get('counterpart') or 'range'} [{t}].")
    f.section("Products", specs)
    moves = []
    for e in a["recent_changes"][:5]:
        t = f.cite({"type": "installed_base_event", "id": e["id"],
                    "label": f"{e['customer_name']}: {e['kind'].replace('_', ' ')} {e['brand']} {e['model']}",
                    "link": competitors.account_link(e)})
        moves.append(f"{e['customer_name']}: {e['kind'].replace('_', ' ')} {e['brand']} {e['model']} "
                     f"({e['qty_before']} to {e['qty_after']}) on {day_words(e['at'])} [{t}].")
    f.section("Recent changes", moves)
    return f


async def _market_facts(country: str | None, user: dict) -> Facts:
    data = await markets.market_rows()
    rows = data["items"]
    if country:
        rows = [r for r in rows if r["country"] == country.upper()]
        if not rows:
            raise HTTPException(404, f"No market data for {country}")
    f = Facts("market", rows[0]["name"] if country else "All markets")
    lines = []
    for r in rows[:8]:
        tags = [f.cite(s) for s in r["sources"][:2]]
        cite = f" [{', '.join(tags)}]" if tags else ""
        lines.append(f"{r['name']}: {plural(r['customers'], 'customer')}, {plural(r['prospects'], 'prospect')}, "
                     f"{plural(r['competitor_units'], 'competitor unit')}, our units {r['our_units']}, estimated potential "
                     f"{_money(r['est_potential_php_minor'])}{' (untapped)' if r['untapped'] else ''}{cite}.")
    f.section("Market potential", lines + [f"Potential is a placeholder estimate: {data['formula']}."])
    sig_lines = []
    for s in await markets.latest_signals(country.upper() if country else None, 8):
        t = f.cite({"type": "market_signal", "id": s["_id"], "label": s["title"],
                    "link": f"/intel/markets?signal={s['_id']}"})
        val = f", est. USD {s['est_value_minor'] / 100:,.0f}" if s.get("est_value_minor") else ""
        sig_lines.append(f"{s['kind'].title()}: {s['title']} ({s.get('company')}, {s.get('country')}{val}) [{t}].")
    f.section("Expansions, investments and technology", sig_lines)
    untapped = [r for r in rows if r["untapped"]]
    f.section("Untapped markets", [f"{r['name']} has no JB Elite customer yet but {plural(r['prospects'], 'prospect')} and "
                                   f"{plural(r['signals'], 'market signal')}"
                                   + (f" [{', '.join(f.cite(s) for s in r['sources'][:2])}]" if r["sources"] else "")
                                   + "." for r in untapped[:5]])
    return f


async def _targets_facts(country: str | None, user: dict) -> Facts:
    flt = {**scope_filter(user), **({"country": country.upper()} if country else {})}
    ranked = await competitors.rank_targets(flt, 8)
    f = Facts("targets", markets.COUNTRY_NAMES.get(country.upper(), country.upper()) if country else "All territories")
    lines, plans = [], []
    for r in ranked:
        tags = [f.cite(s) for s in r["sources"][:3]]
        lines.append(f"#{r['rank']} {r['customer_name']} ({r['country']}): {plural(r['units'], 'unit')} of "
                     f"{', '.join(r['models'][:3])}, score {r['score']}, est. value {_money(r['est_value_php_minor'])}; "
                     f"{'; '.join(r['reasons'][:3])} [{', '.join(tags)}].")
        plans.append(f"{r['customer_name']}: {' Then '.join(p.rstrip('.') + '.' for p in r['plan'][:3])} [{tags[0]}]")
    f.section("Accounts to target", lines)
    f.section("Penetration plans", plans[:5])
    return f


async def build_facts(kind: str, ref: str | None, user: dict) -> Facts:
    if kind == "competitor":
        return await _competitor_facts(ref, user)
    if kind == "market":
        return await _market_facts(ref, user)
    return await _targets_facts(ref, user)


def _scope_key(user: dict) -> str:
    cos = user.get("company_ids") or []
    return "*" if "*" in cos else ",".join(sorted(cos))


async def generate(kind: str, ref: str | None, user: dict) -> dict:
    facts = await build_facts(kind, ref, user)
    if not facts.sources:
        raise HTTPException(409, "There is no data to brief on yet")
    data = await llm.structured("market_brief", SYSTEM, facts.text(), SCHEMA, ref=f"{kind}:{ref or ''}")
    if data is None:
        raise HTTPException(502, "The AI analyst is unavailable right now; try again later")
    valid = {f"S{i}" for i in range(1, len(facts.sources) + 1)}
    sections = []
    for s in data.get("sections") or []:
        ids = [x for x in (s.get("source_ids") or re.findall(r"S\d+", s.get("body") or "")) if x in valid]
        sections.append({"heading": s.get("heading") or "", "body": s.get("body") or "",
                         "source_ids": list(dict.fromkeys(ids)),
                         "sources": [facts.sources[int(x[1:]) - 1] for x in dict.fromkeys(ids)]})
    t = now()
    doc = {"_id": new_id("brf"), "kind": kind, "ref": ref, "subject": facts.subject,
           "title": data.get("title") or f"{KIND_TITLES[kind]}: {facts.subject}", "summary": data.get("summary") or "",
           "sections": sections, "sources": facts.sources, "confidence": data.get("confidence"),
           "status": "draft", "created_by": actor(user), "scope_key": _scope_key(user),
           "company_ids": user.get("company_ids") or [], "at": t, "updated_at": t}
    # a brief citing a record that isn't in the facts is outside the rulebook: a person checks it
    cited = {x for s in data.get("sections") or [] for x in (s.get("source_ids") or [])}
    dec = await gateway.decide("market_brief", confidence=data.get("confidence"),
                               proposed={"brief_id": doc["_id"], "title": doc["title"]},
                               context={"brief_id": doc["_id"], "kind": kind, "ref": ref},
                               within_rulebook=cited <= valid,
                               summary=f"{doc['title']} ({len(sections)} sections, {len(facts.sources)} sources)")
    doc["outcome"] = dec["outcome"]
    doc["status"] = "published" if dec["outcome"] == "auto" else "in_review"
    doc["review_id"] = dec.get("review_id")
    await db.market_briefs.insert_one(doc)
    await audit.log(user, "market_brief.created", "market_brief", doc["_id"],
                    after={"kind": kind, "ref": ref, "status": doc["status"], "sources": len(facts.sources)})
    return out(doc)


@gateway.on_resolved("market_brief")
async def _on_review(review: dict, approved: bool, final, user: dict):
    bid = (review.get("context") or {}).get("brief_id")
    if not bid:
        return None
    await db.market_briefs.update_one({"_id": bid, "status": "in_review"},
                                      {"$set": {"status": "published" if approved else "rejected",
                                                "reviewed_by": actor(user), "updated_at": now()}})
    return {"brief_id": bid}


def _visible(user: dict) -> dict:
    """A brief is shown to people with the same company scope as its author (it may quote their accounts)."""
    key = _scope_key(user)
    return {} if key == "*" else {"$or": [{"scope_key": key}, {"created_by.id": user["_id"]}]}


@router.post("/briefs")
async def create_brief(body: BriefIn, user: dict = Depends(require("intel", "create")), _q: dict = Depends(quota.limit("model_ask", 60, model=True))):
    return await generate(body.kind, body.ref, user)


@router.get("/briefs")
async def list_briefs(kind: str | None = None, status: str | None = None, limit: int = Query(50, ge=1, le=200),
                      user: dict = Depends(require("intel"))):
    f = _visible(user)
    if kind:
        f["kind"] = kind
    if status:
        f["status"] = status
    items = [out(b) async for b in db.market_briefs.find(f, {"sections": 0}).sort("at", -1).limit(limit)]
    return {"items": items, "total": await db.market_briefs.count_documents(f)}


@router.get("/briefs/{bid}")
async def get_brief(bid: str, user: dict = Depends(require("intel"))):
    b = await db.market_briefs.find_one({"_id": bid, **_visible(user)})
    if not b:
        raise HTTPException(404, "Brief not found")
    return out(b)

