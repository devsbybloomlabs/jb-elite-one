"""/api/today (P21): the caller's first screen, assembled from the section registry. Every section checks the module
and action it needs, and every list is the caller's own (or their departments'), so a role never sees a number it
could not open."""

from fastapi import APIRouter, Depends, Query

from app.core.auth import current_user
from app.core.dates import local_today
from app.core.rbac import can
from app.modules.today import registry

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
            "figures": figures, "needs": needs[:NEEDS_MAX], "needs_total": len(needs), "lists": lists,
            "shortcuts": shortcuts}


@router.get("")
async def today(user: dict = Depends(current_user)):
    role, screen = registry.screen_for(user)
    return {"role": role, **await assemble(user, screen)}


@router.get("/sections")
async def sections(user: dict = Depends(current_user), kind: str | None = Query(None, pattern="^(figure|needs|list)$")):
    """The sections this person may see (for the lead studio's chips and tests)."""
    return {"items": [{"key": s.key, "label": s.label, "kind": s.kind, "module": s.module, "help": s.help}
                      for s in await registry.visible(user, kind)]}
