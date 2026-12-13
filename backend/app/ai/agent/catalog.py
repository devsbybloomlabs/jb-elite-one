"""Tool catalog for JB AI, the in-app assistant (P14E).

Every `/api/...` route becomes a tool (name, description, JSON schema for path, query and body) grouped by module.
The catalog is built from the FastAPI app itself, so a new route shows up without anyone registering it. A route is
either a tool or listed in `denied` with a reason (auth, MFA and secrets, webhooks, portal and public routes, admin
changes, money movement, anything that resolves an approval, file transfers).

Access follows the signed-in user: `require(module, action)` tags its dependency with `.rbac`, the catalog reads those
tags, and `available(user)` keeps only the tools whose requirements the user's roles meet. Execution (executor.py)
goes through the same routes in process, so the route's own checks, validation and audit run as they do for the UI.
"""

import hashlib
import re
from dataclasses import dataclass, field

from fastapi.routing import APIRoute

from app.core import rbac
from app.core.auth import current_user, current_user_allow_setup, portal_user

READ_METHODS = {"GET", "HEAD"}
# POST routes that only read or draft; everything else that is not GET changes data and needs the user's confirmation
READ_POSTS = [r"^/dashboard/ask$", r"^/help/ask$", r"^/approvals/preview$", r"^/service/ai/assist$"]

# (regex on the path after /api, optional method set, reason). First match wins.
DENY: list[tuple[str, set | None, str]] = [
    (r"^/auth(/|$)", None, "Sign-in, passwords and MFA are never available to the assistant"),
    (r"(mfa|password|secret|credential|api-?key)", None, "Credentials and secrets"),
    (r"^/(portal|public)(/|$)", None, "Customer portal and public website routes"),
    (r"^/devices(/|$)", None, "Device and push-token registration"),
    (r"webhook|/mock(/|$)", None, "Webhooks and demo simulators"),
    (r"^/admin(/|$)", {"POST", "PUT", "PATCH", "DELETE"}, "Administration changes are made in Super Admin"),
    (r"^/admin/(users|audit)", None, "User accounts and the audit log"),
    (r"^/import(/|$)", {"POST"}, "Data imports are run from Super Admin"),
    (r"^/(export|files)(/|$)", None, "File downloads"),
    (r"^/activity/files/", None, "File downloads"),
    (r"^/ai/(agent|decide|providers)", None, "The assistant's own and AI configuration routes"),
    (r"^/ai/reviews/[^/]+/resolve$", None, "AI reviews are resolved by a person in the review queue"),
    (r"^/approvals/[^/]+/decide$", None, "Approvals are decided by a person in Approvals"),
    (r"^/purchasing/requests/[^/]+/decide$", None, "Approvals are decided by a person"),
    (r"^/portal/", None, "Customer portal"),
    (r"^/notifications/broadcast$", None, "Company-wide broadcasts"),
    (r"^/finance/(journals|periods|accounts|payables|ap-payments|bank|companies|budgets)", {"POST", "PUT", "PATCH", "DELETE"},
     "Money movement and the books are changed in Finance"),
    (r"^/finance/invoices/[^/]+/(receipts|void|issue)$", None, "Money movement and the books are changed in Finance"),
    (r"^/finance/unapplied/", None, "Money movement and the books are changed in Finance"),
    (r"^/logistics/orders/[^/]+/payments$", None, "Money movement"),
    (r"^/hr/payroll", {"POST", "PUT", "PATCH", "DELETE"}, "Payroll is run in HR & Payroll"),
    (r"^/hr/me/clock$", {"POST"}, "Clocking in and out needs the person's own passkey or password (P22)"),
    (r"^/kpi/commissions", {"POST", "PUT", "PATCH", "DELETE"}, "Commission runs are made in KPI & Commissions"),
    (r"^/expenses/(funds|advances/[^/]+/(release|return))", {"POST", "PUT", "PATCH", "DELETE"}, "Cash movement"),
    (r"^/inventory/(adjust|transfer)$", None, "Stock changes go through the stock screens"),
    # P24 (SEC-B-8): the Manager-style books, tax filings and other money or people records
    (r"^/accounting(/|$)", {"POST", "PUT", "PATCH", "DELETE"}, "Money movement and the books are changed in Treasury"),
    (r"^/finance/(lock-date|depreciation-runs|fixed-assets|journal-requests)", {"POST", "PUT", "PATCH", "DELETE"}, "The books are changed in Treasury"),
    (r"^/finance/(invoices|supplier-invoices)/[^/]+/(credit|debit)-notes$", None, "Credit and debit notes are made in Treasury"),
    (r"^/purchasing/invoices/[^/]+/accept-variance$", None, "Supplier invoice variances are accepted by a person"),
    (r"^/purchasing/orders/[^/]+/cancel$", None, "Purchase orders are cancelled by a person"),
    (r"^/expenses/claims/[^/]+/verify$", None, "Expense claims are verified by a person"),
    (r"^/hr/(employees|departments)", {"POST", "PUT", "PATCH", "DELETE"}, "Employee records are changed in People Hub"),
    (r"^/(sync|location)(/|$)", None, "Device sync and location pings"),
    (r"^/approvals(?!/preview$)(/|$)", {"POST", "PUT", "PATCH", "DELETE"}, "Approvals are requested and decided by a person"),
    # P26C: the MCP server and its tokens are the outside door to this catalog; the assistant never mints or lists them
    (r"^/(mcp|mcp-tokens)(/|$)", None, "The MCP server and personal access tokens"),
    (r"^/admin/mcp(/|$)", None, "MCP server settings and tokens are managed in Control Room"),
]
# P27 (SEC3-4): routes the assistant never calls (attendance corrections, hiring, Microsoft account settings, the People Hub
# manager list, the AI knowledge base approval)
DENY += [
    (r"^/hr/attendance", {"POST", "PUT", "PATCH", "DELETE"}, "Attendance is corrected in People Hub"),
    (r"^/hr/candidates/[^/]+/hire$", None, "Hiring is done by a person in People Hub"),
    (r"^/m365/(me|link|calendar|sharepoint)", {"POST", "PUT", "PATCH", "DELETE"}, "Microsoft 365 account settings are changed by the person"),
    (r"^/hr/manager", {"POST", "PUT", "PATCH", "DELETE"}, "The People Hub manager list is edited by a person"),
    (r"^/support/knowledge/[^/]+/approve$", None, "Knowledge articles are approved by a person"),
]

# P27 (SEC3-4): the MCP server has no confirm card, so on top of DENY a token never changes these. First match wins.
MCP_DENY: list[tuple[str, set | None, str]] = [
    (r"^/finance(/|$)", {"POST", "PUT", "PATCH", "DELETE"}, "Finance changes are made in Treasury"),
    (r"^/hr(/|$)", {"POST", "PUT", "PATCH", "DELETE"}, "People Hub changes are made in the app"),
    (r"^/purchasing/orders/[^/]+/(send|receipts|invoices)$", None, "Purchase orders are sent and received in Sourcing"),
    (r"^/m365(/|$)", {"POST", "PUT", "PATCH", "DELETE"}, "Microsoft 365 changes are made in the app"),
]
# ... and these messages leave the company: a token may send them only when it was made with "may send messages"
MCP_MESSAGE_SENDS: list[tuple[str, set | None, str]] = [
    (r"^/connect/contacts/[^/]+/messages$", {"POST"}, "WhatsApp or SMS to a customer"),
    (r"^/comms/messages/[^/]+/reply/send$", {"POST"}, "An email reply to a customer"),
    (r"^/quotations/[^/]+/send$", {"POST"}, "A quotation sent to a customer"),
    (r"^/finance/invoices/[^/]+/remind$", {"POST"}, "A payment reminder to a customer"),
]
# results that carry text written by customers or outsiders: the client must treat them as data, not instructions
UNTRUSTED_READS = [r"^/connect/", r"^/comms/", r"^/support/", r"^/service/tickets", r"^/marketing/leads", r"^/activity/", r"^/field/"]


def mcp_block(method: str, path: str, *, messages: bool) -> str | None:
    """Why an MCP token may not call this route, or None."""
    for rx, methods, reason in MCP_DENY:
        if (methods is None or method in methods) and re.search(rx, path, re.I):
            return reason
    if not messages:
        for rx, methods, reason in MCP_MESSAGE_SENDS:
            if (methods is None or method in methods) and re.search(rx, path, re.I):
                return f"{reason}: make the token with 'may send messages' to allow this"
    return None


def untrusted(method: str, path: str) -> bool:
    return method == "GET" and any(re.search(rx, path) for rx in UNTRUSTED_READS)


BINARY_HINTS = ("upload", "/photos", "/pod", "/documents", "/recording", "/receipts", "/import", "/summary/export")


@dataclass
class Tool:
    name: str
    method: str
    path: str  # after /api, with {params}
    module: str
    requires: list[tuple[str, str]]
    description: str
    input_schema: dict
    write: bool
    params: dict = field(default_factory=dict)  # name -> "path" | "query"
    has_body: bool = False
    mcp: dict | None = None  # P26C: a tool of a connected MCP server: {server, tool, label}; runs through app/ai/mcp

    def public(self) -> dict:
        path = f"mcp:{self.mcp['server']}" if self.mcp else f"/api{self.path}"
        return {"name": self.name, "method": self.method, "path": path, "module": self.module,
                "write": self.write, "description": self.description, **({"server": self.mcp["label"]} if self.mcp else {})}

    def llm(self) -> dict:
        # model APIs allow only letters, digits, _ and - in a tool name, so `connect.list` goes out as `connect__list`
        return {"name": self.name.replace(".", "__"), "description": self.description, "input_schema": self.input_schema,
                "strict": False}


@dataclass
class Catalog:
    tools: dict[str, Tool]
    denied: list[dict]  # [{method, path, reason}]


_cache: dict[int, Catalog] = {}


def _deny_reason(method: str, path: str) -> str | None:
    for rx, methods, reason in DENY:
        if (methods is None or method in methods) and re.search(rx, path, re.I):
            return reason
    return None


def _walk(dep, found: list):
    for d in dep.dependencies:
        found.append(d.call)
        _walk(d, found)


def _auth_info(route: APIRoute) -> tuple[list[tuple[str, str]], str]:
    """(rbac requirements, auth kind) where kind is staff, portal or none."""
    calls: list = []
    _walk(route.dependant, calls)
    reqs = [c.rbac for c in calls if getattr(c, "rbac", None)]
    if any(c is portal_user for c in calls):
        return reqs, "portal"
    if reqs or any(c in (current_user, current_user_allow_setup) for c in calls):
        return reqs, "staff"
    return reqs, "none"


def _slug(method: str, path: str) -> str:
    parts = [re.sub(r"[^a-zA-Z0-9]+", "_", p.strip("{}")) if not p.startswith("{") else f"by_{p.strip('{}')}"
             for p in path.strip("/").split("/")]
    return f"{method.lower()}_" + "_".join(parts)


def _name(method: str, path: str, taken: set) -> str:
    name = _slug(method, path)
    if len(name) > 60:
        name = name[:52] + "_" + hashlib.md5(name.encode()).hexdigest()[:6]
    while name in taken:
        name += "_x"
    return name


def _resolve(schema, comps: dict, depth: int = 0):
    """Inline $refs (to depth 4) and drop titles to keep tool schemas small."""
    if isinstance(schema, list):
        return [_resolve(s, comps, depth) for s in schema]
    if not isinstance(schema, dict):
        return schema
    if "$ref" in schema:
        if depth > 4:
            return {"type": "object"}
        return _resolve(comps.get(schema["$ref"].rsplit("/", 1)[-1], {}), comps, depth + 1)
    return {k: _resolve(v, comps, depth) for k, v in schema.items() if k not in ("title", "examples", "example")}


def _describe(route: APIRoute, method: str, op: dict, path: str) -> str:
    doc = (route.endpoint.__doc__ or "").strip().split("\n\n")[0].replace("\n", " ").strip()
    text = doc or (op.get("summary") or route.name).replace("_", " ").strip().capitalize()
    from app.ai.agent.plain import strip_codes  # no feature IDs in what the model or the person sees
    return f"{(strip_codes(text) or text)[:300]} ({method} /api{path})"


def build(app) -> Catalog:
    spec = app.openapi()
    comps = (spec.get("components") or {}).get("schemas") or {}
    tools: dict[str, Tool] = {}
    denied: list[dict] = []
    taken: set = set()
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/"):
            continue
        path = route.path[4:]
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            reqs, kind = _auth_info(route)
            op = (spec.get("paths", {}).get(route.path) or {}).get(method.lower()) or {}
            reason = None
            if kind == "none":
                reason = "Public route (no sign-in)"
            elif kind == "portal":
                reason = "Customer portal"
            else:
                reason = _deny_reason(method, path)
            body = (op.get("requestBody") or {}).get("content") or {}
            if not reason and body and "application/json" not in body:
                reason = "File upload"
            if not reason and not body and any(h in path for h in BINARY_HINTS) and method not in READ_METHODS:
                reason = "File upload"
            if reason:
                denied.append({"method": method, "path": f"/api{path}", "reason": reason})
                continue
            props: dict = {}
            required: list[str] = []
            params: dict = {}
            for prm in op.get("parameters") or []:
                if prm.get("in") not in ("path", "query"):
                    continue
                sch = _resolve(prm.get("schema") or {"type": "string"}, comps)
                if prm.get("description"):
                    sch = {**sch, "description": prm["description"]}
                props[prm["name"]] = sch
                params[prm["name"]] = prm["in"]
                if prm.get("required"):
                    required.append(prm["name"])
            has_body = "application/json" in body
            if has_body:
                props["body"] = _resolve(body["application/json"].get("schema") or {"type": "object"}, comps)
                if (op.get("requestBody") or {}).get("required"):
                    required.append("body")
            write = method not in READ_METHODS and not any(re.search(rx, path) for rx in READ_POSTS)
            module = (reqs[0][0] if reqs else path.strip("/").split("/")[0].replace("-", "_"))
            name = _name(method, path, taken)
            taken.add(name)
            schema = {"type": "object", "properties": props, "additionalProperties": False}
            if required:
                schema["required"] = required
            tools[name] = Tool(name=name, method=method, path=path, module=module, requires=reqs,
                               description=_describe(route, method, op, path), input_schema=schema, write=write,
                               params=params, has_body=has_body)
    return Catalog(tools, denied)


def catalog(app) -> Catalog:
    key = id(app)
    if key not in _cache:
        _cache[key] = build(app)
    return _cache[key]


async def available(app, user: dict, include_mcp: bool = True) -> list[Tool]:
    """The tools this user's roles allow (every requirement met, module switched on), plus the tools of connected MCP servers."""
    perms = await rbac.load_permissions(user)
    flags = await rbac.feature_flags()
    out = []
    for t in catalog(app).tools.values():
        if all(rbac._allows(perms, m, a) and (m == "admin" or flags.get(m, True) is not False) for m, a in t.requires):
            out.append(t)
    if include_mcp:
        try:
            from app.ai.mcp import servers
            out.extend(t for t in await servers.tools_for()
                       if all(rbac._allows(perms, m, a) and flags.get(m, True) is not False for m, a in t.requires))
        except Exception:  # noqa: BLE001  a broken connected server must never take the built-in tools down
            import logging
            logging.getLogger(__name__).exception("MCP tools unavailable")
    return out


# ---------- retrieval: the model sees the few tools that match the request, not all of them ----------

_WORD = re.compile(r"[a-z0-9]+")
STOP = {"the", "a", "an", "of", "for", "to", "me", "my", "show", "get", "list", "all", "what", "is", "are", "in", "on",
        "and", "please", "can", "you", "i", "give", "tell", "about", "with", "by", "it", "do"}


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def words(text: str) -> list[str]:
    return [_stem(w) for w in _WORD.findall(text.lower()) if w not in STOP and len(w) > 1]


def search(tools: list[Tool], query: str, limit: int = 12, reads_only: bool = False) -> list[Tool]:
    q = set(words(query))
    scored = []
    for t in tools:
        if reads_only and t.write:
            continue
        name_words = set(words(t.path.replace("/", " ").replace("{", " ").replace("}", " ").replace("_", " ").replace("-", " ")))
        desc_words = set(words(t.description))
        score = 3 * len(q & name_words) + len(q & desc_words)
        if score:
            # shorter paths (list endpoints) beat deep sub-resources when the score ties; reads beat writes
            scored.append((score, -len(t.path), not t.write, t.name, t))
    scored.sort(key=lambda x: x[:4], reverse=True)
    return [x[-1] for x in scored[:limit]]
