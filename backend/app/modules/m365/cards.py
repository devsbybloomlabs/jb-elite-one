"""Adaptive Cards the Teams bot sends (P26D). Pure functions, no I/O."""

from app.core.links import base_url

SCHEMA = "http://adaptivecards.io/schemas/adaptive-card.json"


def _card(body: list, actions: list | None = None) -> dict:
    return {"type": "AdaptiveCard", "$schema": SCHEMA, "version": "1.4", "body": body, "actions": actions or []}


def _open(title: str, link: str | None) -> list:
    return [{"type": "Action.OpenUrl", "title": "Open in JB Elite One", "url": f"{base_url(None, 'APP_BASE_URL', 'PORTAL_BASE_URL')}{link}"}] if link else []


def _money(a: dict) -> str | None:
    if a.get("amount_minor") is None:
        return None
    return f"{a.get('currency') or 'PHP'} {a['amount_minor'] / 100:,.2f}"


def approval_card(a: dict, *, can_act: bool = True) -> dict:
    step = a["steps"][a["current"]] if a.get("steps") else {}
    facts = [{"title": "Requested by", "value": (a.get("requester") or {}).get("name") or "-"},
             {"title": "Type", "value": (a.get("doc_type") or "").replace("_", " ")},
             {"title": "Waiting for", "value": (step.get("role") or "").replace("_", " ")}]
    if _money(a):
        facts.insert(1, {"title": "Amount", "value": _money(a)})
    body = [{"type": "TextBlock", "text": "Approval needed", "size": "Small", "isSubtle": True},
            {"type": "TextBlock", "text": a["title"], "weight": "Bolder", "size": "Medium", "wrap": True},
            {"type": "FactSet", "facts": facts}]
    if a.get("reason"):
        body.append({"type": "TextBlock", "text": a["reason"], "wrap": True, "isSubtle": True})
    actions = _open("", a.get("link") or f"/approvals/{a['_id']}")
    if can_act:
        body.append({"type": "Input.Text", "id": "comment", "placeholder": "Reason (needed to reject)", "isMultiline": True})
        actions = [{"type": "Action.Submit", "title": "Approve", "style": "positive", "data": {"verb": "approve", "approval_id": a["_id"]}},
                   {"type": "Action.Submit", "title": "Reject", "style": "destructive", "data": {"verb": "reject", "approval_id": a["_id"]}},
                   *actions]
    return _card(body, actions)


def decided_card(a: dict, by: str, approved: bool, comment: str | None = None) -> dict:
    final = a.get("status")
    word = "Approved" if approved else "Rejected"
    more = " Next step is waiting." if approved and final == "pending" else ""
    body = [{"type": "TextBlock", "text": f"{word} by {by}", "weight": "Bolder", "color": "Good" if approved else "Attention"},
            {"type": "TextBlock", "text": a["title"], "wrap": True}]
    if comment:
        body.append({"type": "TextBlock", "text": comment, "wrap": True, "isSubtle": True})
    if more:
        body.append({"type": "TextBlock", "text": more.strip(), "isSubtle": True})
    return _card(body, _open("", f"/approvals/{a['_id']}"))


def alert_card(title: str, body: str = "", link: str | None = None, tier: str = "standard") -> dict:
    parts = [{"type": "TextBlock", "text": title, "weight": "Bolder", "wrap": True,
              "color": "Attention" if tier in ("urgent", "admin") else "Default"}]
    if body:
        parts.append({"type": "TextBlock", "text": body, "wrap": True, "isSubtle": True})
    return _card(parts, _open("", link))


def brief_card(b: dict) -> dict:
    body = [{"type": "TextBlock", "text": b.get("greeting") or "Good morning", "weight": "Bolder", "size": "Medium"},
            {"type": "TextBlock", "text": b.get("summary") or "", "wrap": True}]
    for h in (b.get("highlights") or [])[:5]:
        body.append({"type": "TextBlock", "text": f"- {h['text']}", "wrap": True, "spacing": "None"})
    fa = b.get("first_action") or {}
    if fa.get("text"):
        body.append({"type": "TextBlock", "text": f"First: {fa['text']}", "weight": "Bolder", "wrap": True})
    return _card(body, _open("", fa.get("link") or "/home"))


def text_card(text: str) -> dict:
    return _card([{"type": "TextBlock", "text": text, "wrap": True}])
