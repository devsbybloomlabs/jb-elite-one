"""Runs a catalog tool as the signed-in user, in process (P14E).

The request goes through the FastAPI app itself (httpx ASGITransport) with the user's own bearer token, so route
dependencies (RBAC, company scope, feature flags), validation, audit and the idempotency middleware behave exactly as
they do for the browser. The assistant has no database access of its own.
"""

import json
import re
from typing import Any
from urllib.parse import quote

import httpx

from app.ai.agent.catalog import Tool

MAX_ITEMS = 15
MAX_CHARS = 6000

# UI page for a tool's data, longest matching prefix wins (path after /api)
UI_PAGES = [
    ("/customers", "/sales/customers"), ("/equipment", "/sales/equipment"), ("/opportunities", "/sales"),
    ("/quotations", "/sales/quotations"), ("/inventory", "/inventory"), ("/purchasing", "/purchasing"),
    ("/logistics/shipments", "/logistics/shipments"), ("/logistics", "/logistics"),
    ("/comms/tasks", "/comms/tasks"), ("/comms", "/comms"), ("/support", "/support"),
    ("/service/work-orders", "/service/work-orders"), ("/service/machines", "/service/machines"),
    ("/service/metrics", "/service/metrics"), ("/service", "/service"),
    ("/intel/forecast/shortfalls", "/intel/shortfalls"), ("/intel/forecast", "/intel"),
    ("/intel/cross-sell", "/intel/cross-sell"), ("/intel/competitors", "/intel/competitors"),
    ("/intel/markets", "/intel/markets"), ("/intel/briefs", "/intel/briefs"), ("/intel/targets", "/intel/targets"),
    ("/intel/comparison", "/intel/comparison"), ("/intel", "/intel"),
    ("/finance", "/finance"), ("/expenses", "/expenses"), ("/hr/me", "/me"), ("/hr", "/hr"), ("/kpi", "/kpi"),
    ("/field", "/field"), ("/marketing", "/marketing"), ("/dashboard", "/dashboard"), ("/approvals", "/approvals"),
    ("/ai/reviews", "/ai/reviews"), ("/notifications", "/notifications"), ("/activity", "/home"), ("/help", "/help"),
]


def ui_link(path: str) -> str:
    best = ""
    target = "/home"
    for prefix, to in UI_PAGES:
        if path.startswith(prefix) and len(prefix) > len(best):
            best, target = prefix, to
    return target


def split_args(tool: Tool, args: dict) -> tuple[str, dict, Any, str | None]:
    """(url path, query, body, error)."""
    url = tool.path
    for name, where in tool.params.items():
        if where == "path":
            v = args.get(name)
            if v in (None, ""):
                return "", {}, None, f"Missing '{name}'"
            url = url.replace("{" + name + "}", quote(str(v), safe=""))
    query = {k: v for k, v in args.items() if tool.params.get(k) == "query" and v not in (None, "")}
    return url, query, args.get("body") if tool.has_body else None, None


async def run(app, token: str, tool: Tool, args: dict, *, idempotency_key: str | None = None) -> dict:
    """{ok, status, data, error}. Never raises for an HTTP error; the route's own message comes back as `error`."""
    url, query, body, err = split_args(tool, args or {})
    if err:
        return {"ok": False, "status": 422, "data": None, "error": err}
    headers = {"Authorization": f"Bearer {token}"}
    if idempotency_key and tool.write:
        headers["Idempotency-Key"] = idempotency_key
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://ace.local",
                                 timeout=60) as client:
        r = await client.request(tool.method, f"/api{url}", params=query or None,
                                 json=body if tool.has_body and body is not None else None, headers=headers)
    try:
        data = r.json()
    except ValueError:
        data = r.text[:2000]
    if r.is_success:
        return {"ok": True, "status": r.status_code, "data": data, "error": None}
    detail = data.get("detail") if isinstance(data, dict) else data
    if isinstance(detail, list):  # FastAPI validation errors
        detail = "; ".join(f"{'.'.join(str(x) for x in e.get('loc', [])[1:])}: {e.get('msg')}" for e in detail[:4])
    return {"ok": False, "status": r.status_code, "data": None, "error": str(detail)[:400]}


# ---------- shaping results ----------

def trim(value: Any, depth: int = 0) -> Any:
    """Cap list length and string size so a tool result fits a model turn."""
    if isinstance(value, list):
        out = [trim(v, depth + 1) for v in value[:MAX_ITEMS]]
        if len(value) > MAX_ITEMS:
            out.append(f"... {len(value) - MAX_ITEMS} more")
        return out
    if isinstance(value, dict):
        return {k: trim(v, depth + 1) for k, v in value.items() if not k.startswith("_")}
    if isinstance(value, str) and len(value) > 300:
        return value[:300] + "..."
    return value


def for_model(result: dict) -> str:
    body = {"ok": result["ok"], "status": result["status"]}
    body["data" if result["ok"] else "error"] = trim(result["data"]) if result["ok"] else result["error"]
    text = json.dumps(body, default=str)
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + " ...(truncated)"


NAME_KEYS = ("name", "title", "subject", "label", "description", "customer_name")
CODE_KEYS = ("number", "code", "reference", "ref", "sku", "serial_no", "invoice_no", "so_number")
STATUS_KEYS = ("status", "stage", "priority", "state")
FIGURE_KEYS = ("balance", "outstanding", "amount", "total", "forecast", "value", "best", "qty", "on_hand", "days_overdue",
               "due_date", "due_at", "value_minor", "forecast_minor", "most_likely_minor", "weighted_minor", "actual_minor",
               "balance_minor", "total_minor", "amount_minor", "outstanding_minor")


def _figure(k: str, v) -> str:
    """Money fields end in _minor (integer cents): show them as amounts."""
    if k.endswith("_minor"):
        return f"{k[:-6].replace('_', ' ')} {v / 100:,.0f}"
    return f"{k.replace('_', ' ')} {v:,}"


def rows_of(data: Any) -> tuple[list[dict], bool]:
    """(rows, is_list): the records in a list answer, and whether the answer was a list at all (an empty one counts)."""
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)], True
    if isinstance(data, dict):
        for k in ("items", "rows", "results", "data", "invoices", "tasks", "tickets"):
            if isinstance(data.get(k), list):
                return [r for r in data[k] if isinstance(r, dict)], True
        for v in data.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v, True
    return [], False


def _first(row: dict, keys) -> str | None:
    for k in keys:
        v = row.get(k)
        if v not in (None, "") and not isinstance(v, (dict, list)):
            return str(v)
    return None


def row_label(row: dict) -> str:
    name, code = _first(row, NAME_KEYS), _first(row, CODE_KEYS)
    parts = [p for p in (name, code) if p] or [str(row.get("id") or "Record")]
    head = " - ".join(dict.fromkeys(parts))
    extra = []
    status = _first(row, STATUS_KEYS)
    if status:
        extra.append(status)
    for k in FIGURE_KEYS:
        v = row.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            extra.append(_figure(k, v))
        elif isinstance(v, str) and k.endswith(("_date", "_at")):
            extra.append(f"{k.replace('_', ' ')} {v[:10]}")
        if len(extra) >= 3:
            break
    return f"{head} ({', '.join(extra)})" if extra else head


def humanize(key: str) -> str:
    return re.sub(r"[_\s]+", " ", key).strip().capitalize()


def summarize(tool: Tool, data: Any) -> str:
    """Plain-language one-paragraph digest of a result, used by the mock planner and as the card summary."""
    rows, is_list = rows_of(data)
    parts = [x for x in tool.path.strip("/").split("/") if not x.startswith("{")]
    if parts and parts[-1] in ("summary", "list", "overview") and len(parts) > 1:
        parts = parts[:-1]
    noun = parts[-1].replace("-", " ").replace("_", " ") if parts else "items"
    if isinstance(data, dict) and isinstance(data.get("answer"), str):
        steps = [f"{i}. {x}" for i, x in enumerate(data.get("steps") or [], 1) if isinstance(x, str)]
        return (data["answer"] + ("\n" + "\n".join(steps) if steps else ""))[:1500]
    if rows:
        total = data.get("total") if isinstance(data, dict) and isinstance(data.get("total"), int) else len(rows)
        lines = [f"- {row_label(r)}" for r in rows[:5]]
        totals = data.get("totals") if isinstance(data, dict) and isinstance(data.get("totals"), dict) else None
        if totals:
            lines.insert(0, "Totals: " + ", ".join(_figure(k, v) for k, v in totals.items()
                                                    if isinstance(v, (int, float)) and k.endswith("_minor") and v)[:300])
        more = f"\n...and {total - 5} more." if total > 5 else ""
        return f"Found {total} item{'' if total == 1 else 's'} in {noun}:\n" + "\n".join(lines) + more
    if is_list:
        return f"No {noun} found."
    if isinstance(data, dict):
        scalars = [(k, v) for k, v in data.items() if isinstance(v, (str, int, float, bool)) and not k.startswith("_")
                   and k not in ("id", "created_at", "updated_at")]
        if scalars:
            return "; ".join(f"{humanize(k)}: {v}" for k, v in scalars[:8]) + "."
        return f"Returned data for {noun}."
    return str(data)[:300]


def sources_for(tool: Tool, data: Any) -> list[dict]:
    page = ui_link(tool.path)
    label = " > ".join(humanize(p) for p in tool.path.strip("/").split("/") if not p.startswith("{"))
    src = [{"type": "page", "id": tool.name, "label": label, "link": page}]
    if tool.path == "/customers":
        for r in rows_of(data)[0][:5]:
            if r.get("code"):
                src.append({"type": "customer", "id": r["code"], "label": row_label(r), "link": f"/sales/customers/{r['code']}"})
    if isinstance(data, dict) and isinstance(data.get("sources"), list):  # an answer that already cites its sources
        for c in data["sources"][:5]:
            if isinstance(c, dict) and c.get("link"):
                src.append({"type": c.get("type", "page"), "id": str(c.get("id", "")), "label": c.get("label", ""),
                            "link": c["link"]})
    return src
