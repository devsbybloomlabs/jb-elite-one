"""An in-process fake MCP server (P26C) so demos and tests work offline: `MockTransport` plugs into `McpClient`.

Each fake server has a few tools. Read tools carry `readOnlyHint`, write tools do not, so the JB AI catalog treats them
the way it treats real ones. Data is synthetic."""

import json

import httpx

PROTOCOL = "2025-06-18"

TOOLS: dict[str, list[dict]] = {
    "connect": [
        {"name": "list_conversations", "description": "List recent customer conversations (WhatsApp and inbox) with their last message.",
         "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer"}}},
         "annotations": {"readOnlyHint": True}},
        {"name": "get_contact", "description": "Look up a contact by name or phone number.",
         "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
         "annotations": {"readOnlyHint": True}},
        {"name": "send_message", "description": "Send a WhatsApp message to a contact.",
         "inputSchema": {"type": "object", "properties": {"contact": {"type": "string"}, "text": {"type": "string"}}, "required": ["contact", "text"]}},
    ],
    "m365": [
        {"name": "list_calendar_events", "description": "List the user's upcoming Outlook calendar events.",
         "inputSchema": {"type": "object", "properties": {"days": {"type": "integer"}}},
         "annotations": {"readOnlyHint": True}},
        {"name": "search_mail", "description": "Search the user's Outlook mail by keyword.",
         "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
         "annotations": {"readOnlyHint": True}},
        {"name": "create_event", "description": "Create an Outlook calendar event.",
         "inputSchema": {"type": "object", "properties": {"subject": {"type": "string"}, "start": {"type": "string"}}, "required": ["subject", "start"]}},
    ],
    "custom": [
        {"name": "ping", "description": "Check the server answers.", "inputSchema": {"type": "object", "properties": {}},
         "annotations": {"readOnlyHint": True}},
        {"name": "create_note", "description": "Save a note.", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    ],
}

DATA = {
    "list_conversations": [{"contact": "Maria Santos (Cavite Fab)", "last_message": "Can you confirm the delivery date?", "channel": "whatsapp"},
                           {"contact": "Ken Ito (Osaka Test Lab)", "last_message": "Thanks, quote received.", "channel": "email"}],
    "get_contact": {"name": "Maria Santos", "phone": "+63 917 000 0000", "company": "Cavite Fab"},
    "list_calendar_events": [{"subject": "Customer visit: Cavite Fab", "start": "tomorrow 10:00"}, {"subject": "Weekly sales sync", "start": "Fri 14:00"}],
    "search_mail": [{"subject": "RE: Quotation follow-up", "from": "buyer@example.com"}],
    "ping": {"pong": True},
}


def _handle(server: str, msg: dict) -> dict | None:
    method, rid = msg.get("method"), msg.get("id")
    if rid is None:
        return None
    tools = TOOLS.get(server, TOOLS["custom"])
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}}, "serverInfo": {"name": f"mock-{server}", "version": "1.0"}}
    elif method == "tools/list":
        result = {"tools": tools}
    elif method == "tools/call":
        p = msg.get("params") or {}
        if p.get("name") not in {t["name"] for t in tools}:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": "Unknown tool"}}
        data = DATA.get(p["name"], {"ok": True, "echo": p.get("arguments") or {}})
        result = {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found"}}
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def MockTransport(server: str) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        reply = _handle(server, json.loads(request.content))
        return httpx.Response(202) if reply is None else httpx.Response(200, json=reply)
    return httpx.MockTransport(handler)
