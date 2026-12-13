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

from app.ai.agent import plain
from app.ai.agent.catalog import Tool

MAX_ITEMS = 15
MAX_CHARS = 6000

# The page in the app for a tool's data, longest matching API prefix wins (path after /api): (app path, where it is)
UI_PAGES = [
    ("/customers", "/sales/customers", "Deal Room · Customers"), ("/equipment", "/sales/equipment", "Deal Room · Equipment due"),
    ("/opportunities", "/sales", "Deal Room · Pipeline"), ("/quotations", "/sales/quotations", "Deal Room · Quotations"),
    ("/inventory/alerts", "/inventory/alerts", "Stockroom · Reorder alerts"), ("/inventory", "/inventory", "Stockroom"),
    ("/purchasing/orders", "/purchasing/orders", "Sourcing · Purchase orders"), ("/purchasing", "/purchasing", "Sourcing"),
    ("/logistics/shipments", "/logistics/shipments", "Freight Hub · Shipments"), ("/logistics", "/logistics", "Freight Hub"),
    ("/comms/tasks", "/comms/tasks", "The Desk · Tasks"), ("/comms", "/comms", "The Desk"), ("/support", "/support", "Care Line"),
    ("/service/work-orders", "/service/work-orders", "Service Bay · Work orders"),
    ("/service/machines", "/service/machines", "Service Bay · Machines"), ("/service/metrics", "/service/metrics", "Service Bay · Metrics"),
    ("/service/pm", "/service/pm", "Service Bay · PM and contracts"), ("/service/contracts", "/service/pm", "Service Bay · PM and contracts"),
    ("/service/schedule", "/service/map", "Service Bay · Dispatch and map"), ("/service/map", "/service/map", "Service Bay · Dispatch and map"),
    ("/service/me", "/service/my", "Service Bay · My jobs"), ("/service", "/service", "Service Bay · Tickets"),
    ("/intel/forecast/shortfalls", "/intel/shortfalls", "Radar · Shortfalls"), ("/intel/forecast", "/intel", "Radar · Forecast"),
    ("/intel/cross-sell", "/intel/cross-sell", "Radar · Cross-sell"), ("/intel/competitors", "/intel/competitors", "Radar · Competitors"),
    ("/intel/market", "/intel/markets", "Radar · Markets"), ("/intel/markets", "/intel/markets", "Radar · Markets"),
    ("/intel/briefs", "/intel/briefs", "Radar · Briefs"), ("/intel/targets", "/intel/targets", "Radar · Targets"),
    ("/intel/comparison", "/intel/comparison", "Radar · Comparison"), ("/intel/scorecards", "/intel", "Radar"), ("/intel", "/intel", "Radar"),
    ("/finance/invoices", "/finance/sales-invoices", "Treasury · Sales invoices"), ("/finance/segments", "/finance/budget", "Treasury · Budget and segments"),
    ("/finance/statements", "/finance/statements", "Treasury · Statements"),
    ("/finance/payables", "/finance/purchase-invoices", "Treasury · Purchase invoices"),
    ("/finance/bank", "/finance/bank-reconciliations", "Treasury · Bank reconciliations"),
    ("/finance/journals", "/finance/journal-entries", "Treasury · Journal entries"),
    ("/accounting/bir", "/finance/tax-forms", "Treasury · Tax forms"),
    ("/finance", "/finance", "Treasury · Summary"), ("/accounting", "/finance", "Treasury"),
    ("/expenses/approvals", "/expenses/approvals", "Expenses · Approvals"), ("/expenses", "/expenses", "Expenses · My claims"),
    ("/hr/me/payslips", "/account/work/payslips", "Account · My work · Payslips"), ("/hr/me/leave", "/account/work/leave", "Account · My work · Leave"),
    ("/hr/me/attendance", "/account/work/attendance", "Account · My work · Attendance"), ("/hr/me", "/account/work", "Account · My work"),
    ("/hr/leave", "/hr/leave", "People Hub · Leave and overtime"), ("/hr/overtime", "/hr/leave", "People Hub · Leave and overtime"),
    ("/hr/attendance", "/hr/attendance", "People Hub · Attendance"), ("/hr/employees", "/hr", "People Hub · Employees"),
    ("/hr/requisitions", "/hr/recruitment", "People Hub · Recruitment"), ("/hr/payroll", "/hr/payroll", "People Hub · Payroll"),
    ("/hr", "/hr", "People Hub"),
    ("/kpi/me", "/account/work/kpis", "Account · My work · KPIs"), ("/kpi", "/kpi", "Scoreboard"),
    ("/field/targets", "/field/targets", "Fieldwork · Targets"), ("/field", "/field", "Fieldwork"), ("/marketing", "/marketing", "Spotlight"),
    ("/dashboard", "/dashboard", "Command Deck"), ("/approvals", "/approvals", "Sign-off Desk"),
    ("/ai/reviews", "/ai/reviews", "Sign-off Desk · AI review queue"), ("/notifications", "/notifications", "Alerts"),
    ("/activity", "/home", "Home Base"), ("/help", "/help", "Help Desk"),
    ("/connected", "/home", "Connected app"),
]


def _page(path: str) -> tuple[str, str]:
    best, target, label = "", "/home", "Home Base"
    for prefix, to, where in UI_PAGES:
        if path.startswith(prefix) and len(prefix) > len(best):
            best, target, label = prefix, to, where
    return target, label


def ui_link(path: str) -> str:
    return _page(path)[0]


def where(path: str) -> dict:
    """{label, link}: the page in the app this data comes from, for the step card and the sources."""
    link, label = _page(path)
    return {"label": label, "link": link}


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
    if tool.mcp:  # a connected MCP server's tool (P26C); the server has its own key, there is no route to call
        from app.ai.mcp import servers
        return await servers.call(tool.mcp["server"], tool.mcp["tool"], args or {})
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
        out = {}
        for k, v in value.items():
            if k.startswith("_"):
                continue
            out[k] = trim(v, depth + 1)
            if k.endswith("_minor") and isinstance(v, int) and not isinstance(v, bool):
                cur = "PHP" if "_php_" in k else value.get("currency")
                out[k[:-6] + "_display"] = plain.money(v, cur)
        return out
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


def _figure(k: str, v, currency: str | None = None) -> str:
    """Money fields end in _minor (integer cents): show them as amounts with the currency."""
    if k.endswith("_minor"):
        name = k[:-6].replace("_php", "").replace("_", " ")
        return f"{name} {plain.money(v, 'PHP' if '_php' in k else currency)}"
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
    if not name and not code:  # rows from a connected MCP server: no known name field, so lead with its first text value
        name = next((v for k, v in row.items() if isinstance(v, str) and v and k != "id" and len(v) <= 80), None)
    parts = [p for p in (name, code) if p] or [str(row.get("id") or "Record")]
    head = " - ".join(dict.fromkeys(parts))
    extra = []
    status = _first(row, STATUS_KEYS)
    if status:
        extra.append(plain.words(status))
    for k in FIGURE_KEYS:
        v = row.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            extra.append(_figure(k, v, row.get("currency")))
        elif isinstance(v, str) and k.endswith(("_date", "_at")):
            extra.append(f"{k.replace('_', ' ')} {plain.day(v)}")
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
            lines.insert(0, "Totals: " + ", ".join(_figure(k, v, data.get("currency")) for k, v in totals.items()
                                                    if isinstance(v, (int, float)) and k.endswith("_minor") and v)[:300])
        more = f"\n...and {total - 5} more." if total > 5 else ""
        return f"Found {total} item{'' if total == 1 else 's'} in {noun}:\n" + "\n".join(lines) + more
    if is_list:
        return f"No {noun} found."
    if isinstance(data, dict):
        scalars = [(k, v) for k, v in data.items() if isinstance(v, (str, int, float, bool)) and not k.startswith("_")
                   and k not in ("id", "created_at", "updated_at")]
        if scalars:
            def show(k, v):
                if k.endswith("_minor") and isinstance(v, int):
                    return _figure(k, v, data.get("currency"))
                if isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}", v):
                    return f"{humanize(k)}: {plain.day(v)}"
                return f"{humanize(k)}: {plain.words(v) if isinstance(v, str) else v}"
            return "; ".join(show(k, v) for k, v in scalars[:8]) + "."
        return f"Returned data for {noun}."
    return str(data)[:300]


def sources_for(tool: Tool, data: Any) -> list[dict]:
    w = where(tool.path)
    src = [{"type": "page", "id": tool.name, "label": w["label"], "link": w["link"]}]
    if tool.path == "/customers":
        for r in rows_of(data)[0][:5]:
            if r.get("code"):
                src.append({"type": "customer", "id": r["code"], "label": row_label(r), "link": f"/sales/customers/{r['code']}"})
    if tool.path == "/customers/{code}" and isinstance(data, dict) and data.get("code"):
        src.append({"type": "customer", "id": data["code"], "label": data.get("name") or data["code"],
                    "link": f"/sales/customers/{data['code']}"})
    if isinstance(data, dict) and isinstance(data.get("sources"), list):  # an answer that already cites its sources
        for c in data["sources"][:5]:
            if isinstance(c, dict) and c.get("link"):
                src.append({"type": c.get("type", "page"), "id": str(c.get("id", "")), "label": c.get("label", ""),
                            "link": c["link"]})
    return src
