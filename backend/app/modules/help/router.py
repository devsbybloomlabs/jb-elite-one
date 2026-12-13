"""Help center (SUP-04): staff user guides, section search and "Ask how to..." answered from the guides.

Any signed-in staff user may read the guides. Answers cite the guide sections they came from, like every other AI
answer in the system (`sources: [{type, id, label, link}]`)."""

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.core import quota
from app.ai import llm
from app.ai.provider import get_provider
from app.core.auth import current_user
from app.modules.help import guides as lib

router = APIRouter(prefix="/help", tags=["help"])

MIN_SCORE = 2.0  # below this the best section is a weak, one-word match: say we don't know instead of guessing
RELATIVE = 0.6   # other sections are cited when they score within 60% of the best one
SYSTEM = ("You answer JB Elite One staff questions about how to use the system, using ONLY the guide sections given. "
          "Reply in plain English with short numbered steps where it helps, and name buttons and tabs exactly as the "
          "guide does. If the sections do not answer the question, say so. Do not invent features. No em dashes.")


def _source(s: lib.Section) -> dict:
    return {"type": "doc", "id": f"{s.guide}#{s.anchor}", "label": f"{s.guide_title}: {s.heading}",
            "link": f"/help/{s.guide}#{s.anchor}"}


def _guide_row(g: lib.Guide) -> dict:
    return {"slug": g.slug, "title": g.title, "summary": g.summary, "roles": g.roles, "primary": g.primary}


@router.get("/guides")
async def list_guides(user: dict = Depends(current_user)):
    return {"items": [_guide_row(g) for g in lib.library().values()]}


@router.get("/guides/{slug}")
async def get_guide(slug: str, user: dict = Depends(current_user)):
    g = lib.library().get(slug)
    if not g:
        raise HTTPException(404, "Guide not found")
    return {**_guide_row(g), "markdown": g.markdown,
            "sections": [{"heading": s.heading, "anchor": s.anchor, "level": s.level} for s in g.sections]}


@router.get("/search")
async def search(q: str = Query(..., min_length=1, max_length=300), limit: int = Query(10, ge=1, le=30),
                 user: dict = Depends(current_user)):
    hits = lib.search(q, limit)
    return {"query": q, "results": [{
        "guide": s.guide, "guide_title": s.guide_title, "heading": s.heading, "anchor": s.anchor,
        "link": f"/help/{s.guide}#{s.anchor}", "snippet": lib.snippet(s.body, q), "score": round(score, 3),
    } for score, s in hits]}


@router.get("/img/{name}")
async def image(name: str, user: dict = Depends(current_user)):
    if not re.fullmatch(r"[a-z0-9-]+\.(png|jpg)", name) or not (lib.IMG_DIR / name).is_file():
        raise HTTPException(404, "Image not found")
    return FileResponse(lib.IMG_DIR / name, headers={"Cache-Control": "private, max-age=3600"})


class AskBody(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)


def _extractive(best: lib.Section) -> tuple[str, list[str]]:
    """Answer built straight from the best section (used with the mock provider and when the model fails)."""
    steps = lib.steps(best.body)
    if steps:
        return f"From the {best.guide_title} guide, \"{best.heading}\":", steps
    return f"From the {best.guide_title} guide, \"{best.heading}\": {lib.snippet(best.body, '', 400)}", []


@router.post("/ask")
async def ask(body: AskBody, user: dict = Depends(current_user), _q: dict = Depends(quota.limit("model_ask", 60, model=True))):
    q = body.question.strip()
    hits = lib.search(q, 5)
    if not hits or hits[0][0] < MIN_SCORE:
        return {"answer": "I couldn't find this in the user guides. Try different words, browse the guide list, "
                          "or ask your manager or super admin.",
                "steps": [], "sources": [], "confident": False,
                "suggestions": [{"slug": g.slug, "title": g.title} for g in list(lib.library().values())[:6]]}
    top = hits[0][0]
    cited = [s for score, s in hits if score >= top * RELATIVE][:3]
    answer, steps = _extractive(cited[0])
    if get_provider().name != "mock":
        context = "\n\n".join(f"[{s.guide_title} > {s.heading}]\n{s.body}" for s in cited)
        text = await llm.complete("help_answer", SYSTEM, f"Guide sections:\n{context}\n\nQuestion: {q}",
                                  fast=True, ref=cited[0].guide)
        if text:
            answer, steps = text.strip(), []
    return {"answer": answer, "steps": steps, "sources": [_source(s) for s in cited], "confident": True}
