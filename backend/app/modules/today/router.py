"""/api/today (P21): the caller's first screen, assembled from the section registry. Every section checks the module
and action it needs, and every list is the caller's own (or their departments'), so a role never sees a number it
could not open."""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import current_user
from app.core.dates import local_today
from app.core.rbac import can
from app.modules.today import registry, team

router = APIRouter(prefix="/today", tags=["today"])
NEEDS_MAX = 3


async def assemble(user: dict, screen: dict) -> dict:
    day = local_today()
    figures = await registry.build(user, screen.get("figures", [])[:4], day)
    needs_sections = await registry.build(user, screen.get("needs", []), day)
    seen, needs = set(), []
    for s in needs_sections:
        for it in s.get("items") or []:
            if it["key"] not in seen:
                seen.add(it["key"])
                needs.append({**it, "section": s["key"]})
    needs.sort(key=lambda it: it.get("urgency", 5))
    # "N more" opens the list behind the first item left off: the section's own more_link, else its registered
    # `more=`, else the sign-off desk for approvals
    cut = needs[NEEDS_MAX:]
    more_link = None
    if cut:
        key = cut[0]["section"]
        src = next((s for s in needs_sections if s["key"] == key), {})
        reg = registry.SECTIONS.get(key)
        more_link = (src.get("more_link") or (reg.more if reg else "")
                     or ("/approvals" if src.get("module") == "approvals" else None))
    lists = await registry.build(user, screen.get("lists", []), day)
    shortcuts = []
    for sc in screen.get("shortcuts", []):
        if sc["module"] is not None and not await can(user, sc["module"], sc.get("perm") or "view"):
            continue
        out = {k: v for k, v in sc.items() if k not in ("perm", "resolve")}
        if sc.get("resolve"):
            fn = registry.RESOLVERS.get(sc["resolve"])
            out["link"] = await fn(user, day) if fn else None
            if not out["link"]:
                continue
        shortcuts.append(out)
    return {"date": day.isoformat(), "title": screen.get("title", "Today"), "intro": screen.get("intro"),
            "figures": figures, "needs": needs[:NEEDS_MAX], "needs_total": len(needs), "needs_more_link": more_link, "lists": lists,
            "shortcuts": shortcuts}


@router.get("")
async def today(user: dict = Depends(current_user)):
    from app.modules.today.studio import first_view, is_lead
    role, screen = registry.screen_for(user)
    view = await first_view(user) if await is_lead(user) else None
    if view:  # P21 I: a lead chose one of their studio views as the first screen; needs and shortcuts stay the role's
        screen = {**screen, **{k: v for k, v in view.items() if k in ("title", "figures", "lists") and v},
                  "needs": view["needs"] or screen.get("needs", [])}
    out = {"role": role, **await assemble(user, screen)}
    if view:
        out["view_id"] = view["view_id"]
    return out


@router.get("/team/workload")
async def team_workload(user: dict = Depends(current_user)):
    """P21 B: open tasks, jobs and deals per member of the departments the caller heads (department_heads rule).
    Anyone who heads no department gets 403, so a rep never sees colleagues' counts."""
    depts = await team.managed_departments(user)
    if not depts:
        raise HTTPException(403, "Only department heads can see their team's workload")
    rows = await team.workload(user, depts)
    return {"departments": depts, "items": rows, "total": len(rows)}


@router.get("/pages/{name}")
async def page(name: str, user: dict = Depends(current_user)):
    """A module's overview built from registry sections (e.g. `hr_overview`, People Hub's Overview tab). 403 when the
    person cannot open the page's module; each section still checks its own module and action."""
    registry._load()
    p = registry.PAGES.get(name)
    if not p:
        raise HTTPException(404, "No such page")
    if not await can(user, p["module"], p.get("perm") or "view"):
        raise HTTPException(403, f"You don't have {p.get('perm') or 'view'} access to {p['module']}")
    return {"page": name, **await assemble(user, p)}


@router.get("/sections")
async def sections(user: dict = Depends(current_user), kind: str | None = Query(None, pattern="^(figure|needs|list)$")):
    """The sections this person may see (for the lead studio's chips and tests)."""
    return {"items": [{"key": s.key, "label": s.label, "kind": s.kind, "module": s.module, "help": s.help}
                      for s in await registry.visible(user, kind)]}


@router.get("/sections/{key}")
async def one_section(key: str, user: dict = Depends(current_user)):
    """Build one section for the caller (the lead studio's cards, tests). 404 when the key is unknown or the person
    may not see it, so a forbidden section's existence is not revealed."""
    out = await registry.build(user, [key], local_today())
    if not out:
        raise HTTPException(404, "No such section")
    return out[0]
